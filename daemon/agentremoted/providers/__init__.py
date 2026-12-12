"""Provider adapters: everything agent-CLI-specific lives here.

A provider supplies two objects with duck-typed interfaces:

Store — read-only view over the agent's on-disk session transcripts:
    list_projects() -> [{id, cwd, name, session_count, last_active}]
    list_sessions(project_id=None, limit=25, user_only=True) -> [summary]
    search_sessions(query, project_id=None, limit=25, user_only=True)
        -> [summary + {snippet}]  full-text over title + message text
    iter_search_sessions(...)  (optional) yield hits as found for stream=1

`user_only` (the default, and what the app asks for) lists only sessions the
human started: no subagent transcripts the agent spawned for itself, and no
shells that opened and quit without a turn. Lookups by id (get_session /
get_messages) never filter, so a link to any session still resolves.
    get_session(session_id) -> summary | None
    get_messages(session_id, offset=None, limit=50)
        -> {session_id, total, offset, messages: [{uuid, role, ts, text,
            blocks}]} | None

Runner — how one turn is executed as a subprocess (used by jobs.JobManager):
    name                                  "claude" | "grok" | "codex" | "deepseek" | "cursor" | "copilot" | "codebuddy"
    capabilities() -> dict                feature flags for /api/ping
    auth_health() -> dict                 optional CLI/login snapshot for /api/ping
    slash_commands() -> [str]             commands offered to the app
    title_for(text) -> str                (optional) name a session with THIS
                                          harness's own model; "" on failure
    prepare(job, mode) -> (cmd, env)      build the CLI invocation; may set
                                          job.cwd default; raises RunnerError
    handle_stream_line(job, line)         parse one stdout line into events
    tick(job)                             called ~4x/s while running (cheap)
    finalize(job, returncode, stderr_tail) -> bool | None
                                          post-exit fixups; True forces
                                          success, False failure, None means
                                          "returncode == 0 decides"
    cleanup(job)                          delete temp files

The HTTP layer and job manager never branch on the provider name — anything
provider-specific must stay behind these two objects.
"""

from collections import OrderedDict
import os
import re
from pathlib import Path


class RunnerError(Exception):
    """A job could not be started (bad cwd, missing binary, ...)."""


class ProviderBundle:
    """One harness: store + runner + its own job manager."""

    __slots__ = ("name", "store", "runner", "jobs")

    def __init__(self, name, store, runner, jobs):
        self.name = name
        self.store = store
        self.runner = runner
        self.jobs = jobs


def build_one(config, name: str):
    """Return (store, runner) for a single named provider.

    The store is handed the runner's `title_for` so a session is named by the
    harness that owns it (see ../titles.py). Post-wired rather than passed in,
    because the store is built first and only the runner knows how to talk to
    its CLI.
    """
    name = str(name or "claude").lower()
    store = runner = None
    instances = getattr(config, "provider_instances", {}) or {}
    if not isinstance(instances, dict):
        raise ValueError("provider_instances must be an object")
    if name in instances:
        from ..config import Config
        from .claude import ClaudeStore
        from .claude_instance import ClaudeInstanceRunner
        reserved = {"claude", "grok", "codex", "deepseek", "dsh", "cursor", "copilot",
                    "codebuddy", "api", "sse", "share", "health", "internal", "ws",
                    "cursor-agent", "cursoragent", "github-copilot", "gh-copilot", "cbc", "codebuddy-code"}
        if name in reserved or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name):
            raise ValueError("invalid or reserved provider instance id: %s" % name)
        spec = instances[name]
        if not isinstance(spec, dict) or spec.get("harness") != "claude":
            raise ValueError("provider instance %s requires harness 'claude'" % name)
        if not spec.get("binary") or not spec.get("config_dir"):
            raise ValueError("provider instance %s requires binary and config_dir" % name)
        home = Path(spec["config_dir"]).expanduser().resolve()
        roots = {config.projects_path.resolve(), (Path.home() / ".claude" / "projects").resolve()}
        for other, value in instances.items():
            if other != name and isinstance(value, dict) and value.get("config_dir"):
                roots.add((Path(value["config_dir"]).expanduser().resolve() / "projects"))
        if home / "projects" in roots:
            raise ValueError("provider instances must use distinct config directories")
        env = spec.get("env", {})
        if not isinstance(env, dict) or any(not isinstance(k, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k)
                                             for k in env):
            raise ValueError("provider instance env must contain valid environment names")
        for field in ("models", "slash_commands"):
            if not isinstance(spec.get(field, []), list) or any(
                    not isinstance(v, str) for v in spec.get(field, [])):
                raise ValueError("instance %s must be a list of strings" % field)
        data = dict(config._data)
        data.update(claude_bin=os.path.expanduser(spec["binary"]),
                    projects_dir=str(home / "projects"),
                    models=spec.get("models", []), slash_commands=spec.get("slash_commands", []),
                    claude_env={**{k: "" for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
                                "ANTHROPIC_BASE_URL", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_MODEL",
                                "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
                                "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_CUSTOM_HEADERS",
                                "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
                                *[k for k in os.environ if k.startswith("ANTHROPIC_")])},
                                **{k: str(v) for k, v in env.items()}, "CLAUDE_CONFIG_DIR": str(home)},
                    provider_instance=name)
        scoped = Config(data)
        store = ClaudeStore(scoped.projects_path, scoped)
        runner = ClaudeInstanceRunner(scoped, name, str(spec.get("label") or name))
    elif name == "claude":
        from .claude import ClaudeRunner, ClaudeStore
        store, runner = ClaudeStore(config.projects_path, config), ClaudeRunner(config)
    elif name == "grok":
        from .grok import GrokRunner, GrokStore
        store, runner = GrokStore(config.grok_home_path, config), GrokRunner(config)
    elif name == "codex":
        from .codex import CodexRunner, CodexStore
        store, runner = CodexStore(config.codex_home_path, config), CodexRunner(config)
    elif name in ("deepseek", "dsh"):
        from .deepseek import DeepseekRunner, DeepseekStore
        from .dsh_host import DshHost
        host = DshHost(config)
        store = DeepseekStore(config, host=host)
        runner = DeepseekRunner(config, host=host)
    elif name in ("cursor", "cursor-agent", "cursoragent"):
        from .cursor import CursorRunner, CursorStore
        store, runner = CursorStore(config.cursor_home_path, config), CursorRunner(config)
    elif name in ("copilot", "github-copilot", "gh-copilot"):
        from .copilot import CopilotRunner, CopilotStore
        store, runner = CopilotStore(config.copilot_home_path, config), CopilotRunner(config)
    elif name in ("codebuddy", "cbc", "codebuddy-code"):
        from .codebuddy import CodebuddyRunner, CodebuddyStore
        store, runner = CodebuddyStore(config.codebuddy_home_path, config), CodebuddyRunner(config)
    if store is not None:
        titler = getattr(runner, "title_for", None)
        if callable(titler):
            store.titler = titler
        return store, runner
    raise ValueError(
        "unknown provider %r (expected 'claude', 'grok', 'codex', 'deepseek', 'cursor', 'copilot', or 'codebuddy')"
        % name)


def build(config):
    """Back-compat: (store, runner) for config.provider / first of providers."""
    names = config.provider_names() if hasattr(config, "provider_names") else [
        str(getattr(config, "provider", "claude") or "claude").lower()]
    return build_one(config, names[0])


def build_all(config, job_manager_cls):
    """OrderedDict name → ProviderBundle for every configured harness."""
    bundles = OrderedDict()
    for name in config.provider_names():
        store, runner = build_one(config, name)
        jobs = job_manager_cls(getattr(runner, "config", config), runner)
        # The runner's interactive manager creates "watch" jobs for panels in
        # panes it only adopted, so it needs the job manager.
        try:
            runner.jobs = jobs
        except Exception:  # pragma: no cover - a runner may forbid attributes
            pass
        bundles[name] = ProviderBundle(name, store, runner, jobs)
    if not bundles:
        raise ValueError("no providers configured")
    return bundles


def metadata(runner):
    """Public instance metadata, with the harness palette as its fallback."""
    from ..palette import palette_for
    harness = getattr(runner, "harness", runner.name)
    label = getattr(runner, "label", "") or palette_for(harness).get("label", runner.name)
    palette = palette_for(harness)
    palette["label"] = label
    return {"harness": harness, "label": label, "palette": palette}
