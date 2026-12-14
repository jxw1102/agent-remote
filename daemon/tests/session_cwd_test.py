"""A session carried to this host from another one gets a folder that exists.

A transcript opens with the folder its session was started in. Copied to
another machine it still opens with the first machine's path; the daemon
used to hand that path out as the session's folder, and a terminal started
"in" it came up in the home folder instead.

Run:  python3 tests/session_cwd_test.py
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentremoted.providers import claude as claude_mod  # noqa: E402
from agentremoted.providers.claude import ClaudeStore, _demunged, _munged  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("  [%s] %s%s" % ("ok" if cond else "FAIL", name,
                           (" — " + str(detail)) if detail and not cond else ""))
    if not cond:
        failures.append(name)


def write(path, cwds, sid="s", branches=None):
    """A transcript whose lines carry these cwds (and branches), in order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for i, cwd in enumerate(cwds):
            f.write(json.dumps({
                "type": "user" if i % 2 == 0 else "assistant",
                "sessionId": sid, "cwd": cwd,
                "gitBranch": branches[i] if branches else "main",
                "timestamp": "2026-12-01T00:00:%02dZ" % (i % 60),
                "message": {"role": "user" if i % 2 == 0 else "assistant",
                            "content": "line %d" % i},
            }) + "\n")
    return path


print("a session's folder on this host")
root = Path(os.path.realpath(tempfile.mkdtemp(prefix="arcwd")))
try:
    projects = root / "claude-projects"
    here = root / "work" / "my.proj-one"          # '.', '-' : lossy to munge
    here.mkdir(parents=True)
    sub = here / "app" / "src"
    sub.mkdir(parents=True)
    other = root / "work" / "elsewhere"
    other.mkdir()
    store = ClaudeStore(projects)
    FOREIGN = "/Users/someone.else/Gitzone/my.proj-one"
    proj = projects / _munged(str(here))

    check("the munge is Claude's: every non-alphanumeric is '-'",
          _munged("/Users/a.b/Git zone/x-y_z") == "-Users-a-b-Git-zone-x-y-z")

    # 1. Started here: the opening folder is the session's folder, untouched.
    p = write(proj / "local.jsonl", [str(here), str(sub)], branches=["first", "later"])
    row = store._session_summary(p, light=True)
    check("a session started here keeps its opening folder", row["cwd"] == str(here))
    check("and the branch it opened on", row["git_branch"] == "first", row["git_branch"])

    # 2. Started elsewhere, continued here: the folder it is filed under,
    #    which the transcript went on to record, not the first machine's.
    p = write(proj / "moved.jsonl", [FOREIGN, FOREIGN, str(here), str(here), str(sub), str(other), str(sub)],
              branches=["mac-branch", "mac-branch", "old", "feature", "feature", "x", "feature"])
    row = store._session_summary(p, light=True)
    check("a session carried here gets the folder it is filed under", row["cwd"] == str(here), row["cwd"])
    check("with the branch last recorded in that folder, not the first machine's",
          row["git_branch"] == "feature", row["git_branch"])

    # 3. Copied here and never run: nothing in it names a local folder, so
    #    the project folder's name is found on disk.
    claude_mod._demunge_cache.clear()
    p = write(proj / "fresh.jsonl", [FOREIGN, FOREIGN + "/app"], branches=["mac-branch", "mac-branch"])
    row = store._session_summary(p, light=True)
    check("a freshly copied session gets the folder its project name stands for",
          row["cwd"] == str(here), row["cwd"])
    check("and no branch: the first machine's says nothing about a folder here",
          row["git_branch"] == "", row["git_branch"])
    check("the name is found though '.', '-' and '/' all read '-'",
          _demunged(_munged(str(here))) == str(here), _demunged(_munged(str(here))))

    # 4. Filed under a name that is no folder here: the most recent folder
    #    the transcript names that exists.
    claude_mod._demunge_cache.clear()
    stray = projects / "-nowhere-at-all-on-this-host"
    p = write(stray / "stray.jsonl", [FOREIGN, str(other), str(sub)])
    got = store._session_summary(p, light=True)["cwd"]
    check("else the most recent folder it names that exists", got == str(sub), got)

    # 5. Nothing it names exists: the opening folder is reported as it is.
    p = write(stray / "lost.jsonl", [FOREIGN, FOREIGN + "/app"], branches=["mac-branch", "mac-branch"])
    row = store._session_summary(p, light=True)
    check("a session with no folder here reports the one it has, branch and all",
          row["cwd"] == FOREIGN and row["git_branch"] == "mac-branch", (row["cwd"], row["git_branch"]))

    # 6. The projects list reads the same way.
    files = [proj / "moved.jsonl"]
    got = store._project_cwd(proj, files)
    check("the project's folder is resolved the same way", got == str(here), got)

    # 7. A folder that merely shares a prefix is not taken for it.
    claude_mod._demunge_cache.clear()
    (root / "work" / "my").mkdir()
    check("a folder that only starts the same is not taken",
          _demunged(_munged(str(here))) == str(here))
    check("a name that is no folder gives nothing",
          _demunged("-nowhere-at-all-on-this-host") == "")
finally:
    shutil.rmtree(root, ignore_errors=True)

print()
if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("all ok")
