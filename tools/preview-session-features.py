#!/usr/bin/env python3
"""Local feature preview with disposable, simulated sessions; no real agents.
Run from any folder: python3 tools/preview-session-features.py [--port 8847]
"""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import threading
import time
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
# Reuse the test doubles: they set a fresh temporary HOME/config before any
# daemon modules are imported. Never read or modify the real daemon state.
spec = importlib.util.spec_from_file_location('feature_fixtures', ROOT / 'daemon/tests/session_features_test.py')
fixtures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixtures)
from agentremoted.server import make_server, platform
from agentremoted.config import Config
from agentremoted.providers import ProviderBundle

class DemoStore(fixtures.Store):
    def __init__(self, provider, app, cwd):
        super().__init__(provider, cwd)
        self.app = app
    def get_session(self, sid):
        row = super().get_session(sid)
        if row:
            row.update(title=self.app, first_prompt='Work on '+self.app, last_active=time.time()-60,
                       model={'claude':'claude-opus-4-6','codex':'gpt-5.3-codex','copilot':'default'}[self.name])
        return row
    def get_messages(self, sid, offset=None, limit=50, **kw):
        if sid != self.sid: return None
        messages = [dict(uuid='user', role='user', text='Show me the app preview.', blocks=[]),
                    dict(uuid='reply',role='assistant',text='Here is the image for review.\n\n![App preview](<'+self.cwd+'/preview.jpg>)',blocks=[])]
        start = offset or 0
        return dict(total=len(messages),offset=start,messages=messages[start:start+limit])

class DemoJobs(fixtures.Jobs):
    def start_job(self, **kw):
        job = super().start_job(**kw)
        def finish():
            job.phase='Reviewing project'
            time.sleep(3)
            job.result_text='Demo only: instruction delivered to '+self.name+'. No real agent was contacted and no app was installed.'
            job.status='done'
        threading.Thread(target=finish,daemon=True).start()
        return job

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8847)
    args=parser.parse_args()
    bundles={}
    for provider,app in [('claude','BlackBerry Slack'),('codex','Agent Remote'),('copilot','BlackBerry Maps')]:
        cwd=Path(fixtures.HOME)/app.replace(' ','-').lower()
        cwd.mkdir()
        shutil.copyfile(ROOT/'docs/cover.jpg',cwd/'preview.jpg')
        bundles[provider]=ProviderBundle(provider,DemoStore(provider,app,str(cwd)),fixtures.Runner(provider),DemoJobs(provider))
    cfg=Config(dict(bind='127.0.0.1',port=args.port))
    platform.node=lambda:'Demo machine · simulated sessions'
    server=make_server(cfg,'demo-preview',bundles)
    handler=server.RequestHandlerClass
    original=handler._route_get
    def route(self):
        if urlparse(self.path).path in ('/','/web'):
            body=(ROOT/'web/dist/agent-remote.html').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers();self.wfile.write(body)
            return
        return original(self)
    handler._route_get=route
    print('Demo coordinator: http://127.0.0.1:%d/coordinator#token=demo-preview'%args.port,flush=True)
    print('Demo Web client: http://127.0.0.1:%d/web'%args.port,flush=True)
    print('Disposable sessions only. Token: demo-preview. Ctrl-C to stop.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();shutil.rmtree(fixtures.HOME,ignore_errors=True)
if __name__=='__main__':main()
