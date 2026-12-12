"""Keep the daemon answering when the machine is busy.

On a loaded Mac (a build on every core, a shader compiler pile-up) a
daemon at the default priority waits its turn behind all of it, and the
phone's request times out although the daemon itself has little to do.
So the daemon runs at the highest CPU priority it can get:

* Under launchd the plist asks for it (``Nice`` -20 and ``ProcessType``
  Interactive, which also exempts it from background throttling). launchd
  applies a negative nice even to a user agent.
* Run any other way, it raises itself here. That works as root (the Linux
  VPS under systemd) and quietly does nothing for an ordinary user.

A child inherits its parent's nice value, and that is wanted for most of
them: answering a sessions list runs dozens of quick ``tmux capture-pane``
and ``git`` calls, and at a load of 50 each of those took half a second at
normal priority. They, and the tmux server that serves them, stay up with
the daemon.

The agents themselves must not. A headless turn or a TUI pane is the heavy
work the person asked for; at -20 it would compete with the rest of the
machine as hard as the daemon does. So the agent processes start back at
``child_nice`` (0 by default):

* headless turns through ``preexec_fn=priority.as_agent``;
* TUI panes, which tmux forks from its (raised) server, through
  ``agent_shell()``, which has the pane's shell lower itself before it
  execs the agent.
"""

import logging
import os
import shlex

log = logging.getLogger("agentremoted.priority")

# How high the daemon asks to go when it raises itself (-20 is the most).
DAEMON_NICE = -20

_child_nice = 0
_enabled = False


def install(enabled=True, child_nice=0):
    """Raise the daemon as far as it may go; remember the agents' level."""
    global _child_nice, _enabled
    try:
        _child_nice = max(-20, min(19, int(child_nice)))
    except (TypeError, ValueError):
        _child_nice = 0
    _enabled = bool(enabled)
    if _enabled:
        try:
            if os.getpriority(os.PRIO_PROCESS, 0) > DAEMON_NICE:
                os.setpriority(os.PRIO_PROCESS, 0, DAEMON_NICE)
        except OSError:
            pass    # not root and not started by launchd: stay where we are
    try:
        now = os.getpriority(os.PRIO_PROCESS, 0)
    except OSError:
        now = None
    log.info("priority: daemon nice %s, agents start at nice %s", now,
             _child_nice if now is not None and now < _child_nice else now)


def as_agent():
    """preexec_fn for an agent process: back to normal priority.

    Runs in the child between fork and exec, so it is one syscall and
    nothing that could take a lock. Raising one's own nice value is always
    allowed, so a daemon that was boosted can always do it.
    """
    try:
        if os.getpriority(os.PRIO_PROCESS, 0) < _child_nice:
            os.setpriority(os.PRIO_PROCESS, 0, _child_nice)
    except OSError:
        pass


def chain(preexec):
    """as_agent, then `preexec`: for a spawn that has its own preexec_fn."""
    def both():
        as_agent()
        preexec()
    return both


def agent_shell(shell_cmd):
    """A tmux pane command that drops to normal priority, then runs.

    The pane is forked by the tmux server, not by the daemon, so the
    daemon cannot hand it a preexec_fn; the pane's own shell lowers itself
    first instead (``renice <n> -p $$``, absolute on BSD and util-linux,
    and allowed because it only ever raises the nice value). If the server
    happens to run at normal priority already, it is a no-op.
    """
    if not _enabled or not shell_cmd:
        return shell_cmd
    return "renice %s -p $$ >/dev/null 2>&1; %s" % (
        shlex.quote(str(_child_nice)), shell_cmd)
