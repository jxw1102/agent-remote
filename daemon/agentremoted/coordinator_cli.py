"""Local tools used by a coordinator's model. JSON in/out; no credentials printed."""
import argparse
import json
from pathlib import Path
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentremoted.config import CONFIG_DIR


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8473')
    parser.add_argument('--coordinator', required=True)
    parser.add_argument('--token-file', type=Path, default=CONFIG_DIR / 'token')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('sessions')
    read = sub.add_parser('read'); read.add_argument('session_id')
    dispatch = sub.add_parser('dispatch')
    dispatch.add_argument('--targets', required=True, help='JSON [{provider,session_id}]')
    dispatch.add_argument('--prompt', required=True)
    sub.add_parser('status')
    wait = sub.add_parser('wait'); wait.add_argument('run_id'); wait.add_argument('--timeout', type=int, default=90)
    args = parser.parse_args()
    token = args.token_file.read_text().strip()
    parsed = urllib.parse.urlparse(args.url)
    if parsed.hostname not in ('127.0.0.1', 'localhost', '::1'):
        parser.error('Coordinator tools are restricted to this machine')
    context = None
    if parsed.scheme == 'https':
        config = json.loads((CONFIG_DIR / 'config.json').read_text())
        context = ssl.create_default_context(cafile=config.get('tls_cert'))
        context.check_hostname = False  # loopback may not be a SAN on the configured host certificate

    def call(path, body=None):
        request = urllib.request.Request(args.url.rstrip('/') + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={'X-Auth-Token': token, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=60, context=context) as response:
            return json.load(response)

    status_path = '/api/coordinator?coordinator=' + urllib.parse.quote(args.coordinator, safe='')
    if args.command == 'sessions':
        data = call('/api/sessions?limit=200')
        data['sessions'] = [{k: s.get(k) for k in ('id', 'provider', 'title', 'cwd', 'model', 'running')}
                            for s in data.get('sessions', []) if s.get('kind') != 'coordinator']
    elif args.command == 'read':
        data = call('/api/sessions/' + urllib.parse.quote(args.session_id, safe='') + '/messages?limit=10')
        data = {'messages': [{k: m.get(k) for k in ('role', 'text', 'images')} for m in data.get('messages', [])]}
    elif args.command == 'dispatch':
        data = call('/api/coordinator', {'prompt': args.prompt, 'targets': json.loads(args.targets),
                                        'request_id': 'agent-' + uuid.uuid4().hex,
                                        'coordinator_key': args.coordinator})
    elif args.command == 'wait':
        deadline = time.monotonic() + max(1, min(args.timeout, 180))
        while True:
            runs = call(status_path).get('runs', [])
            data = next((r for r in runs if r['id'] == args.run_id), None)
            if data is None:
                raise ValueError('Run not found in this coordinator session')
            if (all(t['status'] in ('done', 'error', 'stopped', 'interrupted') for t in data['tasks'])
                    or any(t.get('phase') in ('Needs permission', 'Needs answer') for t in data['tasks'])
                    or time.monotonic() >= deadline):
                break
            time.sleep(2)
    else:
        data = call(status_path)
    print(json.dumps(data, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except urllib.error.HTTPError as e:
        try: message = json.load(e).get('error', str(e.code))
        except (ValueError, AttributeError): message = 'HTTP ' + str(e.code)
        print(json.dumps({'error': message}), file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError) as e:
        print(json.dumps({'error': str(e)}), file=sys.stderr)
        sys.exit(1)
