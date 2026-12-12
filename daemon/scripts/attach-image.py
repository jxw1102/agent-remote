#!/usr/bin/env python3
"""Publish an image from the daemon host into an Agent Remote session."""
import argparse
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', help='PNG/JPEG/GIF/WebP/BMP on the daemon host')
    parser.add_argument('--session', required=True, help='Agent Remote session id')
    parser.add_argument('--caption', default='')
    parser.add_argument('--url', help='Daemon URL; defaults to local config port')
    parser.add_argument('--token-file', type=Path)
    args = parser.parse_args()
    home = Path(os.environ.get('AGENTREMOTED_HOME', str(Path.home() / '.agentremoted')))
    try:
        config = json.loads((home / 'config.json').read_text())
    except (OSError, ValueError):
        config = {}
    url = args.url or 'http://127.0.0.1:%s' % config.get('port', 8473)
    try:
        token = (args.token_file or home / 'token').read_text().strip()
        body = json.dumps({'path': os.path.abspath(os.path.expanduser(args.path)),
                           'caption': args.caption}).encode()
        request = urllib.request.Request(
            url.rstrip('/') + '/api/sessions/' + urllib.parse.quote(args.session, safe='') + '/images',
            data=body, headers={'X-Auth-Token': token, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=60) as response:
            print(json.dumps(json.load(response), ensure_ascii=False))
    except urllib.error.HTTPError as e:
        try:
            detail = json.load(e).get('error', str(e.code))
        except (ValueError, AttributeError):
            detail = str(e.code)
        print('Cannot attach image: ' + detail, file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print('Cannot attach image: ' + str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
