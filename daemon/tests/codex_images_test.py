"""Embedded Codex tool images reach inline clients without leaking source data."""
import base64
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zlib
from unittest.mock import patch

HOME = Path(tempfile.mkdtemp(prefix='agentremote-codex-images-'))
os.environ.update(HOME=str(HOME), AGENTREMOTED_HOME=str(HOME / '.agentremoted'), AGENTREMOTED_NO_KEYCHAIN='1')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentremoted.providers.codex import _build_transcript, _chain_transcript, _codex_step
from agentremoted.session_images import ImageStore
from agentremoted.transcript_images import image_blocks, decode_image
from agentremoted.config import Config
from agentremoted.providers import ProviderBundle
from agentremoted.server import make_server


def png(rgb):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b'\0' + bytes(rgb))) + chunk(b'IEND', b''))


PNG = png((245, 70, 65))
OTHER = png((60, 120, 245))


def image(data=PNG):
    return dict(type='input_image', image_url='data:image/png;base64,' + base64.b64encode(data).decode())


def chat(role, text):
    return dict(type='event_msg', timestamp='2026-12-08T06:00:00Z', payload=dict(
        type='user_message' if role == 'user' else 'agent_message', message=text))


def output(blocks, kind='custom_tool_call_output', ident='tool-images'):
    return dict(type='response_item', timestamp='2026-12-08T06:00:01Z', payload=dict(
        type=kind, id=ident, call_id='call-' + ident, output=blocks))


def rollout(root, rows):
    path = root / 'rollout.jsonl'
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
    return path


class EmbeddedImages(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = ImageStore(self.root / 'archive')
        self.rows = [chat('user', 'Show the screenshots'), output([image(), image(OTHER), image()]),
                     chat('assistant', 'Favorites, discovery and now playing, in that order.')]
        self.path = rollout(self.root, self.rows)

    def tearDown(self):
        self.temp.cleanup()

    def test_roundtrip_order_stable_text_ids_and_retention(self):
        plain = _build_transcript(self.path)
        messages = _build_transcript(self.path, image_sources=True)
        self.assertEqual([(m['uuid'], m['text']) for m in messages if not m.get('_image_sources')],
                         [(m['uuid'], m['text']) for m in plain])
        enriched = self.store.enrich('session', str(self.root), messages)
        images = enriched[1]['images']
        self.assertEqual(len(images), 3)
        self.assertEqual([self.store.read('session', i['id'])[1] for i in images], [PNG, OTHER, PNG])
        self.assertEqual([i['name'] for i in images], ['image-1.png', 'image-2.png', 'image-3.png'])
        wire = json.dumps(enriched)
        self.assertNotIn('data:image', wire)
        self.assertNotIn('_image_sources', wire)
        self.assertNotIn(str(self.path), wire)
        self.assertIn('_image_sources', messages[1])  # shared provider rows were not mutated
        self.assertIsNone(self.store.read('different-session', images[0]['id']))
        self.path.unlink()
        reloaded = ImageStore(self.root / 'archive')
        self.assertEqual(reloaded.enrich('session', str(self.root), messages)[1]['images'], images)

    def test_default_scan_for_share_and_non_media_consumers_has_no_images(self):
        messages = _build_transcript(self.path)
        self.assertEqual(len(messages), 2)
        self.assertFalse(any('_image_sources' in m for m in messages))
        self.assertNotIn('data:image', json.dumps(messages))

    def test_image_visible_before_final_reply(self):
        self.path = rollout(self.root, self.rows[:2])
        messages = self.store.enrich('session', str(self.root), _build_transcript(self.path, image_sources=True))
        self.assertEqual(len(messages[-1]['images']), 3)
        self.assertEqual(messages[-1]['role'], 'assistant')

    def test_function_output_json_and_mcp_content(self):
        content = {'content': [{'type': 'image', 'mimeType': 'image/png', 'data': base64.b64encode(PNG).decode()}]}
        record = output(json.dumps(content), kind='function_call_output')
        self.assertEqual(decode_image(image_blocks(record['payload'])[0]), PNG)
        record = output([dict(type='image_url', image_url={'url': image()['image_url']})])
        self.assertEqual(decode_image(image_blocks(record['payload'])[0]), PNG)

    def test_untrusted_text_user_images_and_remote_urls_are_not_imported(self):
        self.assertFalse(image_blocks({'type': 'message', 'role': 'user', 'output': [image()]}))
        self.assertFalse(image_blocks(output([dict(type='input_image', image_url='https://example.com/a.png')])['payload']))
        self.assertFalse(image_blocks(output([dict(type='input_text', text=json.dumps(image()))])['payload']))
        self.assertFalse(image_blocks(output([dict(type='input_image', image_url='data:image/svg+xml;base64,AAAA')])['payload']))
        with self.assertRaises(ValueError):
            decode_image(dict(type='input_image', image_url='data:image/png;base64,not base64!'))
        with patch('agentremoted.transcript_images.MAX_IMAGE_BYTES', 4):
            with self.assertRaises(ValueError):
                decode_image(image())

    def test_process_steps_keep_text_without_base64(self):
        record = output([dict(type='input_text', text='Screenshot captured.'), image()])
        step = _codex_step(record, 1)
        wire = json.dumps(step)
        self.assertIn('Screenshot captured', wire)
        self.assertNotIn('data:image', wire)
        self.assertNotIn(base64.b64encode(PNG).decode(), wire)

    def test_fork_cut_hides_rewound_images_and_preserves_chat_ids(self):
        child = self.root / 'child.jsonl'
        child.write_text(json.dumps(chat('assistant', 'Continued')) + '\n')
        segments = [('parent', str(self.path), 1), ('child', str(child), None)]
        messages = _chain_transcript(segments, image_sources=True)
        self.assertEqual([m['uuid'] for m in messages], ['u0', 'a1'])
        self.assertFalse(any(m.get('_image_sources') for m in messages))


class ApiImages(unittest.TestCase):
    def test_owner_api_transports_retained_images(self):
        root = HOME / 'http'
        root.mkdir(exist_ok=True)
        path = rollout(root, [chat('user', 'Show screenshots'), output([image(), image(OTHER), image()]),
                              chat('assistant', 'Here are the three screenshots.')])
        class Store:
            supports_image_sources = True
            def get_session(self, sid):
                return dict(id=sid, cwd=str(root), provider='codex') if sid == 'test-session' else None
            def get_messages(self, sid, offset=None, limit=50, steps=False, image_sources=False):
                messages = _build_transcript(path, image_sources=image_sources)
                start = offset or 0
                return dict(total=len(messages), offset=start, messages=messages[start:start + limit])
        class Runner:
            name = 'codex'
            def capabilities(self): return {}
            def slash_commands(self): return []
        class Jobs:
            def list_jobs(self): return []
            def active_status(self): return []
        server = make_server(Config({'bind': '127.0.0.1', 'port': 0}), 'test-token',
                             {'codex': ProviderBundle('codex', Store(), Runner(), Jobs())})
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = 'http://127.0.0.1:%d' % server.server_port
        def get(route, token='test-token'):
            return urllib.request.urlopen(urllib.request.Request(base + route, headers={'X-Auth-Token': token}), timeout=10)
        try:
            with get('/api/sessions/test-session/messages') as response:
                body = response.read()
            self.assertNotIn(b'data:image', body)
            self.assertNotIn(b'_image_sources', body)
            data = json.loads(body)
            self.assertEqual(data['total'], 3)
            images = data['messages'][1]['images']
            self.assertEqual(len(images), 3)
            for i, original in zip(images, (PNG, OTHER, PNG)):
                route = '/api/sessions/test-session/images/' + i['id']
                with get(route) as response:
                    self.assertEqual(response.headers['Content-Type'], 'image/png')
                    self.assertEqual(response.read(), original)
                with self.assertRaises(urllib.error.HTTPError) as error:
                    get(route, token='wrong')
                self.assertEqual(error.exception.code, 401)
            with get('/api/sessions/test-session/images') as response:
                self.assertEqual(len(json.load(response)['images']), 3)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
