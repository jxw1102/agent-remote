"""Images/coordinator HTTP and lifecycle regressions. Run directly with Python."""
import base64, json, os, sys, tempfile, threading, unittest, urllib.request, urllib.error
from pathlib import Path
HOME = tempfile.mkdtemp(prefix='agentremote-features-')
os.environ.update(HOME=HOME, AGENTREMOTED_HOME=HOME+'/.agentremoted', AGENTREMOTED_NO_KEYCHAIN='1')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agentremoted.session_images import ImageStore, paths
from agentremoted.coordinator import Coordinator
from agentremoted.config import Config
from agentremoted.providers import ProviderBundle
from agentremoted.jobs import Job
from agentremoted.server import make_server
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==')
class Store:
    def __init__(self,name,cwd): self.name,self.cwd,self.sid=name,cwd,name+'-session'
    def get_session(self,sid):
        return dict(id=sid,cwd=self.cwd,title=self.name+' app',model='session-model',provider=self.name) if sid==self.sid else None
    def get_messages(self,sid,offset=None,limit=50,**kw):
        if sid!=self.sid:return None
        messages=[dict(uuid='reply',role='assistant',text='![Preview](<'+self.cwd+'/screen shot.png>)',blocks=[])]
        return dict(total=1,offset=offset or 0,messages=messages[(offset or 0):(offset or 0)+limit])
    def list_sessions(self,*args,**kw):return [self.get_session(self.sid)]
    def list_projects(self):return []
class Runner:
    def __init__(self,name):self.name=name
    def capabilities(self):return {}
    def slash_commands(self):return []
class Jobs:
    def __init__(self,name):self.name,self.jobs,self.started=name,{},[]
    def start_job(self,**kw):
        j=Job(self.name+str(len(self.started)),kw.get('session_id',''),kw['prompt'],kw['cwd'])
        j.provider,j.status,j.model=self.name,'running',kw.get('model')
        self.jobs[j.id]=j;self.started.append(kw);return j
    def get(self,jid):return self.jobs.get(jid)
    def running_for_session(self,sid):return next((j for j in self.jobs.values() if j.session_id==sid and j.status in ('running','starting')),None)
    def list_jobs(self):return [j.brief() for j in self.jobs.values()]
    def active_status(self):return []
class ImagesTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(tempfile.mkdtemp());self.cwd=self.root/'project';self.cwd.mkdir()
        self.path=self.cwd/'screen shot.png';self.path.write_bytes(PNG);self.images=ImageStore(self.root/'archive')
    def test_retention_and_scope(self):
        msg=dict(uuid='r1',role='assistant',text='![Screenshot](<'+str(self.path)+'>)')
        first=self.images.enrich('s',str(self.cwd),[msg])[0]['images'][0]
        self.path.unlink();store=ImageStore(self.root/'archive')
        self.assertEqual(store.enrich('s',str(self.cwd),[msg])[0]['images'][0]['id'],first['id'])
        self.assertEqual(store.read('s',first['id'])[1],PNG);self.assertIsNone(store.read('other',first['id']))
        self.assertNotIn('images',msg)
    def test_versions(self):
        first=self.images.capture('s',str(self.cwd),str(self.path),'first');self.path.write_bytes(PNG+b'changed')
        old=self.images.capture('s',str(self.cwd),str(self.path),'first');new=self.images.capture('s',str(self.cwd),str(self.path),'second')
        self.assertEqual(first['id'],old['id']);self.assertNotEqual(first['id'],new['id'])
        self.assertEqual(self.images.read('s',first['id'])[1],PNG)
    def test_non_raster_and_dimensions(self):
        self.path.write_text('<svg onload="alert(1)"></svg>')
        with self.assertRaises(ValueError):self.images.capture('s',str(self.cwd),str(self.path))
        self.path.write_bytes(PNG[:16]+(100000).to_bytes(4,'big')*2+PNG[24:])
        with self.assertRaises(ValueError):self.images.capture('s',str(self.cwd),str(self.path))
    def test_temporary_images_still_refuse_credentials(self):
        secret = self.cwd / '.ssh' / 'screen.png'
        secret.parent.mkdir()
        secret.write_bytes(PNG)
        with self.assertRaises(ValueError):
            self.images.capture('s', str(self.cwd), str(secret))

    def test_desktop_images_outside_project_are_retained(self):
        from unittest.mock import patch
        desktop = Path(HOME) / 'Desktop' / 'generated-junction-view-demo'
        desktop.mkdir(parents=True, exist_ok=True)
        screenshot = desktop / 'contact sheet.png'; screenshot.write_bytes(PNG)
        # Exclude the usual temp-folder exception so this exercises Desktop.
        inside = __import__('agentremoted.linked_files', fromlist=['_inside'])._inside
        def desktop_only(child, parent):
            return parent == os.path.realpath(Path(HOME) / 'Desktop') and inside(child, parent)
        with patch('agentremoted.session_images.linked_files._inside', side_effect=desktop_only):
            rows = self.images.enrich('desktop-session', str(self.cwd), [dict(
                uuid='desktop-reply', role='assistant', text='![Contact sheet](<' + str(screenshot) + '>)')])
            self.assertEqual(len(rows[0]['images']), 1)
            item = rows[0]['images'][0]
            self.assertEqual(self.images.read('desktop-session', item['id'])[1], PNG)
            screenshot.unlink()
            self.assertEqual(self.images.enrich('desktop-session', str(self.cwd), [dict(
                uuid='desktop-reply', role='assistant', text='![Contact sheet](<' + str(screenshot) + '>)')])[0]['images'][0]['id'], item['id'])
        secret = desktop / '.ssh' / 'secret.png'; secret.parent.mkdir(); secret.write_bytes(PNG)
        with self.assertRaises(ValueError): self.images.capture('s', str(self.cwd), str(secret))
        link = desktop / 'credential.png'; link.symlink_to(secret)
        with self.assertRaises(ValueError): self.images.capture('s', str(self.cwd), str(link))

    def test_relative_encoded_remote(self):
        self.assertEqual(paths('![x](screen%20shot.png) [remote](https://example.com/image.png)',str(self.cwd)),[str(self.path)])
class CoordinatorTest(unittest.TestCase):
    def setUp(self):
        self.path=Path(tempfile.mkdtemp())/'runs.json';self.jobs=Jobs('test')
        self.resolve=lambda t:dict(jobs=self.jobs,start=lambda prompt:self.jobs.start_job(prompt=prompt,session_id=t['session_id'],cwd=HOME))
        self.manager=Coordinator(self.resolve,self.path,interval=100);self.manager.close()
    def target(self,sid):return dict(provider='test',session_id=sid,title=sid)
    def test_serial_and_dedupe(self):
        targets=[self.target('one'),self.target('two')]
        run=self.manager.create('Install',targets,'request-1');duplicate=self.manager.create('Install',targets,'request-1')
        self.assertEqual(run['id'],duplicate['id']);self.manager.tick();self.manager.tick()
        self.assertEqual(len(self.jobs.started),1);self.assertIn('[Machine coordinator ',self.jobs.started[0]['prompt'])
        job=next(iter(self.jobs.jobs.values()));job.status,job.result_text='done','Install verified';self.manager.tick()
        self.assertEqual(len(self.jobs.started),2);self.assertEqual(self.manager.list()[0]['tasks'][0]['result'],'Install verified')
    def test_busy_cancel(self):
        job=self.jobs.start_job(prompt='human work',session_id='one',cwd=HOME)
        run=self.manager.create('Install',[self.target('one')],'request-2');self.manager.tick()
        self.assertEqual(self.manager.list()[0]['tasks'][0]['status'],'waiting');self.manager.cancel(run['id']);job.status='done';self.manager.tick()
        self.assertEqual(len(self.jobs.started),1)
    def test_restart_no_replay(self):
        self.manager.create('Install',[self.target('one')],'request-3');self.manager.tick()
        recovered=Coordinator(self.resolve,self.path,interval=100);recovered.close();recovered.tick()
        self.assertEqual(len(self.jobs.started),1);self.assertEqual(recovered.list()[0]['tasks'][0]['status'],'running')
    def test_launch_barrier(self):
        self.manager.create('Install',[self.target('one')],'request-4');self.manager.runs[0]['tasks'][0]['status']='launching';self.manager._save()
        recovered=Coordinator(self.resolve,self.path,interval=100);recovered.close()
        self.assertEqual(recovered.list()[0]['tasks'][0]['status'],'interrupted');self.assertFalse(self.jobs.started)
class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundles={}
        for name in ('claude','codex'):
            cwd=Path(HOME)/name;cwd.mkdir();(cwd/'screen shot.png').write_bytes(PNG)
            cls.bundles[name]=ProviderBundle(name,Store(name,str(cwd)),Runner(name),Jobs(name))
        cfg=Config({});cfg.bind,cfg.port='127.0.0.1',0;cls.server=make_server(cfg,'test-token',cls.bundles)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start();cls.base='http://127.0.0.1:'+str(cls.server.server_port)
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close()
    def call(self,path,body=None,token='test-token'):
        req=urllib.request.Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers={'X-Auth-Token':token,'Content-Type':'application/json'})
        try:return urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:return e
    def test_compressed_uploads(self):
        import gzip, zlib, hashlib, uuid
        data = (b"repeated diagnostic log line\n" * 120000)
        for encoding, encode in (("gzip", gzip.compress), ("deflate", zlib.compress)):
            uid = uuid.uuid4().hex
            parts = [data[i:i+524288] for i in range(0, len(data), 524288)]
            for i, part in enumerate(parts):
                req = urllib.request.Request(self.base + '/api/attachments?name=compressed-test.tar&upload_id=%s&index=%d&total=%d' % (uid, i, len(parts)),
                    data=encode(part), headers={'X-Auth-Token':'test-token', 'Content-Encoding':encoding})
                with urllib.request.urlopen(req) as response: result = json.load(response)
            path = Path(result['path'])
            self.assertEqual(result['size'], len(data))
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), hashlib.sha256(data).digest())
            path.unlink()
        for body, encoding, status in ((b'broken', 'gzip', 400), (b'raw', 'br', 415),
                (gzip.compress(b'x' * (2*1024*1024+1)), 'gzip', 413)):
            req = urllib.request.Request(self.base + '/api/attachments?name=invalid&upload_id=abcd1234&index=0&total=1',
                data=body, headers={'X-Auth-Token':'test-token','Content-Encoding':encoding})
            with self.assertRaises(urllib.error.HTTPError) as error: urllib.request.urlopen(req)
            self.assertEqual(error.exception.code, status)
        ping = json.load(self.call('/api/ping'))
        self.assertTrue(ping['caps']['attachment_compression'])

    def test_auth_caps(self):
        self.assertEqual(self.call('/api/coordinator',token='wrong').code,401)
        self.assertEqual(self.call('/api/sessions/claude-session/images',token='wrong').code,401)
        self.assertEqual(len(json.load(self.call('/api/sessions?limit=200'))['sessions']),2)
        ping=json.load(self.call('/api/ping'));self.assertTrue(ping['session_images']);self.assertTrue(ping['coordinator'])
        page=self.call('/coordinator',token='');self.assertEqual(page.code,200);self.assertIn("connect-src 'self'",page.headers['Content-Security-Policy'])
    def test_images(self):
        image=json.load(self.call('/api/sessions/claude-session/messages'))['messages'][0]['images'][0]
        response=self.call('/api/sessions/claude-session/images/'+image['id']);self.assertEqual(response.read(),PNG)
        self.assertEqual(response.headers['Content-Type'],'image/png')
        self.assertEqual(self.call('/api/sessions/codex-session/images/'+image['id']).code,404)
        published=json.load(self.call('/api/sessions/claude-session/images',dict(path=self.bundles['claude'].store.cwd+'/screen shot.png',caption='Ready')))
        self.assertEqual(published['image']['caption'],'Ready');self.assertTrue(json.load(self.call('/claude/api/sessions/claude-session/images'))['images'])
    def test_coordinator(self):
        body=dict(prompt='Install existing builds',targets=[dict(provider=n,session_id=b.store.sid) for n,b in self.bundles.items()],request_id='api-request-1')
        run=json.load(self.call('/api/coordinator',body));duplicate=json.load(self.call('/api/coordinator',body));self.assertEqual(run['id'],duplicate['id'])
        self.server.RequestHandlerClass.coordinator.tick();self.assertEqual(sum(len(b.jobs.started) for b in self.bundles.values()),1)
        first=next(iter(self.bundles['claude'].jobs.jobs.values()));self.assertEqual(first.model,'session-model')
        first.status,first.result_text='done','Install verified';self.server.RequestHandlerClass.coordinator.tick()
        self.assertEqual(sum(len(b.jobs.started) for b in self.bundles.values()),2)
        body.update(request_id='invalid-1',targets=[dict(provider='codex',session_id='missing')]);self.assertEqual(self.call('/api/coordinator',body).code,404)
    def test_native_coordinator_session_and_local_tools(self):
        import subprocess
        prefs = self.server.RequestHandlerClass.session_prefs
        bundle = self.bundles['claude']
        body = dict(provider='claude', kind='coordinator', prompt='Coordinate my BlackBerry apps', model='chosen-model')
        response = self.call('/api/sessions/new', body)
        self.assertEqual(response.code, 200)
        started = json.load(response)
        job = bundle.jobs.get(started['job_id'])
        placeholder = 'job:' + job.id
        key = prefs.coordinator_key(placeholder)
        self.assertTrue(key)
        self.assertEqual(prefs.kind(placeholder), 'coordinator')
        self.assertEqual(job.model, 'chosen-model')
        self.assertIn('[Agent Remote coordinator]', job.prompt)
        self.assertIn('coordinator_cli.py', job.prompt)
        self.assertNotIn('test-token', job.prompt)
        self.assertTrue(Path(job.cwd).is_dir())
        # Once the harness identifies its session, the kind and model follow it.
        job.new_session_id = bundle.store.sid
        original_messages = bundle.store.get_messages
        bundle.store.get_messages = lambda sid, *a, **kw: dict(total=1, offset=0, messages=[dict(role='user', text=job.prompt, blocks=[dict(k='user', text=job.prompt)])])
        try:
            transcript = json.load(self.call('/api/sessions/' + bundle.store.sid + '/messages'))
            self.assertEqual(transcript['kind'], 'coordinator')
            self.assertEqual(transcript['coordinator_key'], key)
            self.assertEqual(transcript['messages'][0]['text'], body['prompt'])
            self.assertNotIn('coordinator_cli.py', json.dumps(transcript['messages'][0]['blocks']))
            self.assertEqual(prefs.kind(bundle.store.sid), 'coordinator')
            self.assertEqual(prefs.get(bundle.store.sid)['model'], 'chosen-model')
            from agentremoted.session_prefs import SessionPrefs
            restored = SessionPrefs(prefs.path)
            self.assertEqual(restored.kind(bundle.store.sid), 'coordinator')
            self.assertEqual(restored.coordinator_key(bundle.store.sid), key)
            # Native detail pages request assignments scoped to this session.
            target = dict(provider='codex', session_id=self.bundles['codex'].store.sid)
            run = json.load(self.call('/api/coordinator',dict(prompt='Review only',targets=[target],request_id='native-coordinator-1',coordinator_key=key)))
            own = json.load(self.call('/api/coordinator?coordinator='+key))['runs']
            self.assertEqual([r['id'] for r in own], [run['id']])
            invalid = self.call('/api/coordinator',dict(prompt='Delegate',targets=[dict(provider='claude',session_id=bundle.store.sid)],request_id='native-recursion-1',coordinator_key=key))
            self.assertEqual(invalid.code,400)
            # Exercise the actual command available to the model, not a mock.
            tokenfile = Path(HOME) / '.agentremoted' / 'token'
            tokenfile.parent.mkdir(exist_ok=True)
            tokenfile.write_text('test-token')
            helper = Path(__file__).resolve().parents[1] / 'agentremoted/coordinator_cli.py'
            tool = subprocess.run([sys.executable,str(helper),'--url',self.base,'--coordinator',key,'sessions'],capture_output=True,text=True)
            self.assertEqual(tool.returncode,0,tool.stderr)
            listed = json.loads(tool.stdout)['sessions']
            self.assertTrue(any(row['provider']=='codex' for row in listed))
            self.assertFalse(any(row['id']==bundle.store.sid for row in listed))
            self.assertNotIn('test-token',tool.stdout)
        finally:
            bundle.store.get_messages = original_messages
            prefs.clear(bundle.store.sid)
            prefs.clear(placeholder)
            job.status = 'done'

if __name__=='__main__':unittest.main(verbosity=2)
