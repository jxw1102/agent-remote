"""Named wrappers: isolation, CLI arguments, catalogues and HTTP routing."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.request

ROOT = Path(tempfile.mkdtemp(prefix="remote-instances-")).resolve()
os.environ["AGENTREMOTED_HOME"] = str(ROOT / "daemon")
os.environ["HOME"] = str(ROOT)
os.environ["AGENTREMOTED_NO_KEYCHAIN"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentremoted.config import Config
from agentremoted import providers
from agentremoted.jobs import Job, JobManager
from agentremoted.server import make_server
from agentremoted.providers.claude_instance import InstanceInteractiveManager
from agentremoted.providers.claude_interactive import _Tui


class InstancesTest(unittest.TestCase):
    def setUp(self):
        self.binary = ROOT / "wrapper"
        self.binary.write_text('''#!/usr/bin/env python3
import json, os, sys
sid = "12345678-1234-1234-1234-123456789012"
a = sys.argv
if "--resume" in a: sid = a[a.index("--resume")+1]
print(json.dumps({"type":"system", "subtype":"init", "session_id":sid}))
print(json.dumps({"type":"result", "result":"wrapper:"+os.environ["CLAUDE_CONFIG_DIR"], "is_error":False}))
''')
        self.binary.chmod(0o700)
        self.cfg = Config({"bind": "127.0.0.1", "port": 0,
            "projects_dir": str(ROOT / "native" / "projects"),
            "providers": ["glm", "kimi"], "claude_env": {"SECRET_MAIN": "keep-out"},
            "provider_instances": {n: {"harness": "claude", "binary": str(self.binary),
                "label": n.upper(), "config_dir": str(ROOT / n), "models": [n + "-model"]}
                for n in ("glm", "kimi")}})

    def test_isolation_and_launch(self):
        store, runner = providers.build_one(self.cfg, "glm")
        self.assertEqual(store.root if hasattr(store, "root") else runner.config.projects_path,
                         ROOT / "glm" / "projects")
        with patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "main-secret"}):
            job = Job("test", "", "hello", str(ROOT))
            cmd, env = runner.prepare(job, "bypassPermissions")
        self.assertEqual(cmd[0], str(self.binary))
        self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], "")
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], str(ROOT / "glm"))
        self.assertNotIn("SECRET_MAIN", env)
        self.assertEqual(runner.models(), ["default", "glm-model"])
        self.assertFalse(runner.capabilities()["can_show_usage"])
        self.assertEqual(providers.metadata(runner)["label"], "GLM")
        self.assertEqual(providers.metadata(runner)["harness"], "claude")
        with patch.object(InstanceInteractiveManager, "_adopt_or_reap"), \
             patch.object(InstanceInteractiveManager, "_start_watcher"):
            manager = runner._interactive_mgr()
        self.assertEqual(manager.state_name, "tuis-glm.json")
        self.assertEqual(manager._startup_key("Security notes:\nPress Enter to continue", 0), "Enter")
        self.assertEqual(manager._startup_key("normal composer", 0), "")
        warning = "Claude Code running in Bypass Permissions mode\n❯ No, exit\n  Yes, I accept"
        self.assertEqual(manager._startup_key(warning, 0), "Down")
        self.assertEqual(manager._startup_key(warning.replace("❯ No, exit", "No, exit").replace("  Yes, I accept", "❯ Yes, I accept"), 0), "Enter")
        self.assertTrue(manager._tui_name(str(ROOT)).startswith("cldi-glm-"))
        line = manager._exec_line(_Tui("test", str(ROOT)), [str(self.binary), "hello"], guest=False)
        self.assertIn("CLAUDE_CONFIG_DIR=", line)
        self.assertEqual(manager._project_dir(str(ROOT)), str(ROOT / "glm" / "projects" / str(ROOT).replace("/", "-")))

    def test_separate_transcripts_and_auth(self):
        sid = "22222222-2222-2222-2222-222222222222"
        stores = {}
        for name in ("glm", "kimi"):
            store, runner = providers.build_one(self.cfg, name)
            path = runner.config.projects_path / "-test" / (sid + ".jsonl")
            path.parent.mkdir(parents=True, exist_ok=True)
            record = {"type": "user", "uuid": name, "sessionId": sid,
                      "cwd": str(ROOT), "timestamp": "2026-12-12T10:00:00Z",
                      "message": {"role": "user", "content": name + " only"}}
            path.write_text(json.dumps(record) + "\n")
            store.titler = lambda text: ""
            stores[name] = store
            with patch("agentremoted.providers.claude._read_creds", side_effect=AssertionError("main credentials read")), \
                    patch("agentremoted.providers.claude._mcp_oauth_servers", side_effect=AssertionError("main MCP read")):
                self.assertEqual(runner.auth_health()["mode"], "wrapper")
                self.assertIn(name + "-model", runner.models())
                runner.prepare(Job("isolated", sid, "hello", str(ROOT)), "default")
        for name, store in stores.items():
            messages = store.get_messages(sid)["messages"]
            self.assertEqual(messages[0]["text"], name + " only")

    def test_guest_visibility(self):
        from agentremoted.server import ApiHandler
        from types import SimpleNamespace
        handler = object.__new__(ApiHandler)
        handler.bundles = providers.build_all(self.cfg, lambda cfg, runner: None)
        handler.principal = SimpleNamespace(is_main=False, allows_provider=lambda name: True)
        self.assertEqual(handler._allowed_bundle_items(), [])
        handler.runner = handler.bundles["glm"].runner
        errors = []
        handler._error = lambda code, text: errors.append(code)
        self.assertTrue(handler._deny_if_provider_blocked("glm"))
        self.assertEqual(errors, [403])

    def test_validation(self):
        for change in ({"config_dir": str(ROOT / "native")}, {"binary": ""}, {"harness": "codex"}, {"env": {"bad;name": "x"}}):
            cfg = Config(self.cfg._data)
            cfg._data["provider_instances"] = {**self.cfg.provider_instances,
                "glm": {**self.cfg.provider_instances["glm"], **change}}
            with self.assertRaises(ValueError):
                providers.build_one(cfg, "glm")

    def test_http_catalogue_and_jobs(self):
        bundles = providers.build_all(self.cfg, JobManager)
        server = make_server(self.cfg, "test-token", bundles)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%s" % server.server_address[1]
        def request(path, data=None):
            req = urllib.request.Request(base + path,
                data=json.dumps(data).encode() if data is not None else None,
                headers={"Authorization": "Bearer test-token", "Content-Type": "application/json"})
            return json.load(urllib.request.urlopen(req))
        try:
            ping = request("/api/ping")
            self.assertEqual(ping["providers"], ["glm", "kimi"])
            self.assertEqual(ping["palettes"]["glm"]["label"], "GLM")
            self.assertEqual(ping["provider_details"]["kimi"]["harness"], "claude")
            self.assertEqual(request("/glm/api/ping")["label"], "GLM")
            for name in ("glm", "kimi"):
                created = request("/api/sessions/new", {"provider": name, "cwd": str(ROOT),
                                   "prompt": "hello", "permission_mode": "bypassPermissions"})
                jid = created.get("job_id") or created.get("id")
                self.assertTrue(jid, created)
                for _ in range(100):
                    snap = request("/api/jobs/%s" % jid)
                    if snap["status"] in ("done", "error"): break
                    time.sleep(.05)
                self.assertEqual(snap["status"], "done", snap)
                self.assertEqual(snap["provider"], name)
                self.assertIn(str(ROOT / name), snap["result_text"])
            self.assertNotEqual(bundles["glm"].jobs._persist_name, bundles["kimi"].jobs._persist_name)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
