"""Named Claude Code executables, isolated from the default Claude account."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from .claude import ClaudeRunner
from .claude_interactive import InteractiveManager


class InstanceInteractiveManager(InteractiveManager):
    def __init__(self, config, runner):
        self.prefix = "cldi-%s-" % runner.name
        self.old_prefixes = (self.prefix,)
        self.state_name = "tuis-%s.json" % runner.name
        self.product = runner.name
        super().__init__(config, runner)

    def _startup_key(self, text, nudge_i):
        if "Claude Code running in Bypass Permissions mode" in text and "Yes, I accept" in text:
            selected = next((line for line in text.splitlines() if "❯" in line), "")
            return "Enter" if "Yes, I accept" in selected else "Down"
        if "Security notes:" in text and "Press Enter to continue" in text:
            return "Enter"
        return super()._startup_key(text, nudge_i)

    def _project_dir(self, cwd, isolate_root=""):
        if isolate_root:
            raise ValueError("Claude wrapper instances are owner-only")
        slug = os.path.realpath(cwd).replace("/", "-")
        return str(self.config.projects_path / slug)

    def _extra_exports(self, tui):
        return list(self.config.claude_env.items())


class ClaudeInstanceRunner(ClaudeRunner):
    harness = "claude"

    def __init__(self, config, name, label):
        super().__init__(config)
        self.name, self.label = name, label

    def _interactive_mgr(self):
        with self._interactive_lock:
            if self._interactive is None:
                self._interactive = InstanceInteractiveManager(self.config, self)
            return self._interactive

    def _scope_job(self, job):
        if job.isolate_root:
            raise ValueError("Claude wrapper instances are owner-only")
        job.runner_state["tasks_root"] = str(self.config.projects_path.parent / "tasks")

    def run_alternate(self, job, mode):
        self._scope_job(job)
        return super().run_alternate(job, mode)

    def resume_alternate(self, job):
        self._scope_job(job)
        return super().resume_alternate(job)

    def prepare(self, job, mode):
        self._scope_job(job)
        cmd, env = super().prepare(job, mode)
        env = dict(env or os.environ)
        env.update(self.config.claude_env)
        return cmd, env

    def capabilities(self):
        caps = super().capabilities()
        caps["can_show_usage"] = False
        return caps

    def auth_health(self):
        # A wrapper may obtain credentials itself. Never inspect or refresh
        # the default Claude login to guess whether this instance is signed in.
        found = bool(shutil.which(self.config.claude_bin))
        return {"cli": self.config.claude_bin, "cli_on_path": found,
                "mode": "wrapper", "status": "unknown" if found else "missing",
                "detail": "Wrapper authentication is managed by %s" % self.label}

    def usage(self):
        return {"provider": self.name, "buckets": [],
                "detail": "Usage is managed by the wrapper's model provider"}

    def models(self):
        return list(dict.fromkeys(["default"] + list(self.config.models)))

    def slash_commands(self):
        commands = set(self._BUILTIN_SLASH) | set(self.config.slash_commands)
        home = self.config.projects_path.parent
        commands.update("/" + p.stem for p in (home / "commands").glob("*.md"))
        commands.update("/" + p.parent.name for p in (home / "skills").glob("*/SKILL.md"))
        return sorted(commands)

    def title_for(self, text):
        env = dict(os.environ, **self.config.claude_env)
        try:
            result = subprocess.run(
                [self.config.claude_bin, "-p", "Give a short session title only:\n" + text[:2000],
                 "--output-format", "text", "--no-session-persistence",
                 "--tools", "", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}'],
                env=env, capture_output=True, text=True, timeout=30)
            return result.stdout.strip()[:120] if result.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            return ""

    def _mcp_server_names(self, job):
        names = set(self._seen_mcp_servers)
        home = self.config.projects_path.parent
        for path in (home / ".claude.json", Path(job.cwd or ".") / ".mcp.json"):
            try:
                data = json.loads(path.read_text())
                names.update((data.get("mcpServers") or {}).keys())
                names.update(((data.get("projects") or {}).get(job.cwd, {})
                              .get("mcpServers") or {}).keys())
            except (OSError, ValueError, AttributeError):
                pass
        names.discard("bb10")
        return sorted(names)
