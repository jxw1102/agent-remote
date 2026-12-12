"""Raster image blocks emitted by tools, without interpreting tool text as media."""
import base64
import binascii
import json
import re

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGES = 16
_DATA = re.compile(r'^data:image/(?:png|jpe?g|gif|webp|bmp);base64,', re.I)


def image_blocks(payload):
    """Image objects in a tool output's content; never scan input/developer text."""
    if not isinstance(payload, dict) or payload.get('type') not in ('custom_tool_call_output', 'function_call_output'):
        return []
    output = payload.get('output')
    if isinstance(output, str):
        if not output.lstrip().startswith(('[', '{')):
            return []
        try:
            output = json.loads(output)
        except (ValueError, RecursionError):
            return []
    found = []

    def visit(value, depth=0):
        if depth > 8 or len(found) >= MAX_IMAGES:
            return
        if isinstance(value, list):
            for item in value:
                visit(item, depth + 1)
                if len(found) >= MAX_IMAGES:
                    break
        elif isinstance(value, dict):
            kind = value.get('type')
            url = value.get('image_url')
            if isinstance(url, dict):
                url = url.get('url')
            if kind in ('input_image', 'output_image', 'image_url', 'image') and isinstance(url, str) and _DATA.match(url):
                found.append(value)
            elif kind == 'image' and isinstance(value.get('data'), str) and str(value.get('mimeType') or value.get('mime_type') or '').startswith('image/'):
                found.append(value)
            else:
                # Explicit content containers only. Arbitrary JSON, tool
                # descriptions and quoted examples are not display images.
                for key in ('content', 'output'):
                    if key in value:
                        visit(value[key], depth + 1)
    visit(output)
    return found


def decode_image(block):
    url = block.get('image_url')
    if isinstance(url, dict):
        url = url.get('url')
    if isinstance(url, str):
        match = _DATA.match(url)
        if not match:
            raise ValueError('unsupported image source')
        encoded = url[match.end():]
    else:
        encoded = block.get('data') or ''
    if not isinstance(encoded, str) or len(encoded) > ((MAX_IMAGE_BYTES + 2) // 3) * 4:
        raise ValueError('embedded image too large')
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as e:
        raise ValueError('invalid embedded image') from e
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ValueError('embedded image too large or empty')
    return data


def text_only_output(payload):
    """Keep tool text in process steps, but never dump image base64 as text."""
    output = payload.get('output')
    if not image_blocks(payload):
        return output
    if isinstance(output, str):
        output = json.loads(output)

    def clean(value):
        if isinstance(value, list):
            return [clean(item) for item in value]
        if isinstance(value, dict):
            if value.get('type') in ('input_image', 'output_image', 'image_url', 'image'):
                return {'type': 'input_text', 'text': '[Image attached to conversation]'}
            return {key: clean(item) for key, item in value.items()}
        return value
    return clean(output)
