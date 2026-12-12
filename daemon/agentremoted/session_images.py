"""Immutable session image attachments. No external image/HTTP dependencies."""
import hashlib
import json
import os
import re
import struct
import tempfile
import threading
from pathlib import Path
from urllib.parse import unquote

from .config import CONFIG_DIR
from . import linked_files
from .transcript_images import image_blocks, decode_image

MAX_BYTES = 10 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
MAX_IMAGES = 1000
# Markdown destinations (including relative paths), and plain absolute paths.
_LINK = re.compile(r'!?\[[^\]\n]*\]\(\s*(<[^>]+>|[^)\n]+)\s*\)')
_ABS = re.compile(r'(?<![\w:/])(?:file://|sandbox:)?/[^\s<>`"\[\]()]+\.(?:png|jpe?g|gif|webp|bmp)(?=$|[\s)\]`.,:])', re.I)
_EXT = re.compile(r'\.(?:png|jpe?g|gif|webp|bmp)$', re.I)


def image_info(data):
    """Detect raster bytes; never trust an extension to admit HTML or SVG."""
    if len(data) >= 24 and data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR':
        w, h = struct.unpack('>II', data[16:24])
        kind = 'image/png'
    elif len(data) >= 10 and data[:6] in (b'GIF87a', b'GIF89a'):
        w, h = struct.unpack('<HH', data[6:10])
        kind = 'image/gif'
    elif len(data) >= 30 and data[:2] == b'BM':
        w, h = struct.unpack('<ii', data[18:26])
        h = abs(h)
        kind = 'image/bmp'
    elif len(data) >= 30 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        # Dimensions are optional for WebP; clients decode within their limits.
        kind, w, h = 'image/webp', 0, 0
        if data[12:16] == b'VP8X':
            w = 1 + int.from_bytes(data[24:27], 'little')
            h = 1 + int.from_bytes(data[27:30], 'little')
    elif data[:3] == b'\xff\xd8\xff':
        kind, w, h = 'image/jpeg', 0, 0
        pos = 2
        while pos + 4 <= len(data):
            if data[pos] != 255:
                break
            marker = data[pos + 1]
            pos += 2
            if marker == 255:
                pos -= 1
                continue
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                continue
            size = int.from_bytes(data[pos:pos + 2], 'big')
            if size < 2 or pos + size > len(data):
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF) and size >= 7:
                h, w = struct.unpack('>HH', data[pos + 3:pos + 7])
                break
            pos += size
        if not w or not h:
            raise ValueError('invalid JPEG')
    else:
        raise ValueError('unsupported image (use PNG, JPEG, GIF, WebP or BMP)')
    if (kind != 'image/webp' and (not w or not h)) or w < 0 or h < 0 or w * h > 32_000_000 or max(w, h) > 32768:
        raise ValueError('image dimensions too large')
    return kind, w, h


def paths(text, cwd):
    found = []
    candidates = [m.group(1).strip('<>') for m in _LINK.finditer(text)]
    candidates += [m.group(0) for m in _ABS.finditer(text)]
    for raw in candidates:
        # A quoted Markdown title is not part of the destination.
        raw = re.sub(r'\s+["\'].*$', '', raw)
        raw = unquote(raw).removeprefix('sandbox:').removeprefix('file://')
        raw = linked_files.normalize(raw)
        if not _EXT.search(raw) or re.match(r'^\w+://', raw):
            continue
        p = os.path.abspath(os.path.join(cwd, raw)) if not os.path.isabs(raw) and cwd else raw
        if p not in found:
            found.append(p)
    return found


def anchor_for(message):
    return str(message.get('uuid') or hashlib.sha256(str(message.get('text') or '').encode()).hexdigest())


class ImageStore:
    def __init__(self, root=None):
        self.root = Path(root or CONFIG_DIR / 'images')
        self.lock = threading.RLock()
        try:
            self.rows = json.loads((self.root / 'index.json').read_text())
            if not isinstance(self.rows, list):
                self.rows = []
        except (OSError, ValueError):
            self.rows = []

    def _save(self):
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.root / 'index.tmp'
        tmp.write_text(json.dumps(self.rows), encoding='utf-8')
        tmp.replace(self.root / 'index.json')

    def capture(self, session_id, cwd, path, anchor='', caption='', explicit=False):
        path = linked_files.normalize(path)
        if not os.path.isabs(path):
            path = os.path.abspath(os.path.join(cwd, path))
        if (linked_files._DENY_DIRS.intersection(Path(os.path.realpath(path)).parts)
                or Path(path).name in linked_files._DENY_NAMES
                or Path(os.path.realpath(path)).name in linked_files._DENY_NAMES):
            raise ValueError('image path not allowed')
        with self.lock:
            if not explicit:
                existing = next((r for r in self.rows if r['session_id'] == session_id
                                 and r['path'] == path and r['anchor'] == anchor), None)
                if existing:
                    return self.public(existing)
            real = linked_files.resolve(path, cwd)
            # Agents also deliver screenshots on the Desktop, outside cwd.
            # Admit only linked raster files in these output locations; keep
            # credential checks and byte/dimension limits for every source.
            if not real:
                resolved = os.path.realpath(path)
                output_roots = (tempfile.gettempdir(), '/tmp', str(Path.home() / 'Desktop'))
                if any(linked_files._inside(resolved, os.path.realpath(t)) for t in output_roots):
                    if os.path.isfile(resolved):
                        real = resolved
            if not real:
                raise ValueError('image outside the project, Public, Desktop or temporary folder')
            with open(real, 'rb') as f:
                data = f.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError('image too large (max 10 MB)')
            return self._capture_bytes(session_id, path, anchor, caption, explicit, data)

    def _capture_bytes(self, session_id, path, anchor, caption, explicit, data, name='', ordinal=0):
        with self.lock:
            kind, width, height = image_info(data)
            if not name and path.startswith('embedded:'):
                ext = {'image/jpeg': 'jpg'}.get(kind, kind.split('/')[-1])
                name = 'image-%d.%s' % (ordinal + 1, ext)
            digest = hashlib.sha256(data).hexdigest()
            key = hashlib.sha256((session_id + '\0' + anchor + '\0' + path + '\0' + digest).encode()).hexdigest()[:32]
            existing = next((r for r in self.rows if r['id'] == key), None)
            if existing:
                if explicit:
                    existing['explicit'] = True
                    if caption:
                        existing['caption'] = caption[:500]
                    self._save()
                return self.public(existing)
            if len(self.rows) >= MAX_IMAGES or sum(r['bytes'] for r in self.rows) + len(data) > MAX_TOTAL:
                raise ValueError('session image storage is full (256 MB / 1000 images)')
            self.root.mkdir(parents=True, exist_ok=True)
            target = self.root / digest
            if not target.exists():
                tmp = self.root / (digest + '.tmp')
                tmp.write_bytes(data)
                tmp.replace(target)
            row = dict(id=key, session_id=session_id, path=path, name=name or os.path.basename(path),
                       anchor=anchor, caption=caption[:500], mime=kind, width=width,
                       height=height, bytes=len(data), digest=digest, explicit=explicit)
            self.rows.append(row)
            self._save()
            return self.public(row)

    def capture_embedded(self, session_id, source, anchor, records):
        rollout = str(source.get('rollout') or '')
        line, index = source.get('line'), source.get('index')
        if (not os.path.isabs(rollout) or not isinstance(line, int) or line < 0
                or not isinstance(index, int) or not 0 <= index < 16):
            raise ValueError('invalid embedded image reference')
        path = 'embedded:' + hashlib.sha256(('%s:%d:%d' % (rollout, line, index)).encode()).hexdigest()
        with self.lock:
            existing = next((r for r in self.rows if r['session_id'] == session_id
                             and r['path'] == path and r['anchor'] == anchor), None)
            if existing:
                return self.public(existing)
        key = (rollout, line)
        if key not in records:
            record = None
            with open(rollout, encoding='utf-8') as stream:
                for n, raw in enumerate(stream):
                    if n == line:
                        record = json.loads(raw)
                        break
            if not isinstance(record, dict) or record.get('type') != 'response_item':
                raise ValueError('embedded image record missing')
            records[key] = image_blocks(record.get('payload') or {})
        blocks = records[key]
        if index >= len(blocks):
            raise ValueError('embedded image missing')
        data = decode_image(blocks[index])
        return self._capture_bytes(session_id, path, anchor, '', False, data, ordinal=index)

    @staticmethod
    def public(row):
        return {k: v for k, v in row.items() if k not in ('digest', 'session_id', 'anchor', 'explicit')}

    def list(self, session_id):
        with self.lock:
            return [self.public(r) for r in self.rows if r['session_id'] == session_id]

    def read(self, session_id, image_id):
        with self.lock:
            row = next((r for r in self.rows if r['session_id'] == session_id and r['id'] == image_id), None)
            if not row:
                return None
            try:
                return self.public(row), (self.root / row['digest']).read_bytes()
            except OSError:
                return None

    def enrich(self, session_id, cwd, messages):
        # Stores cache their message dictionaries; never mutate those caches.
        out = []
        records = {}
        for original in messages:
            m = dict(original)
            sources = m.pop('_image_sources', [])
            if m.get('role') == 'assistant':
                text = str(m.get('text') or '')
                anchor = anchor_for(m)
                images = []
                for source in sources[:16]:
                    try:
                        images.append(self.capture_embedded(session_id, source, anchor, records))
                    except (OSError, ValueError, TypeError):
                        pass
                for path in paths(text, cwd)[:16]:
                    try:
                        images.append(self.capture(session_id, cwd, path, anchor))
                    except (OSError, ValueError):
                        pass  # A missing image must never break the transcript.
                with self.lock:
                    images += [self.public(r) for r in self.rows if r['session_id'] == session_id
                               and r['anchor'] == anchor and r.get('explicit')
                               and r['id'] not in {i['id'] for i in images}]
                m['images'] = images
            out.append(m)
        return out
