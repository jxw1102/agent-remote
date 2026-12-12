"""The daemon's priority stays with the daemon; the agents run at normal.

Nobody can lower their nice value without root, so a "boosted daemon" is
simulated by raising the agents' target instead: a daemon at nice N with
child_nice N+5. Quick helpers (git, tmux clients) keep N; agent processes,
headless or in a tmux pane, start at N+5.
"""

import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agentremoted import priority  # noqa: E402

NICE_OF_SH = ["/bin/sh", "-c", "ps -o ni= -p $$"]


def nice_of(cmd, **kw):
    return int(subprocess.run(cmd, capture_output=True, check=True,
                              **kw).stdout.split()[-1])


class Priority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = os.getpriority(os.PRIO_PROCESS, 0)
        if cls.base > 14:
            raise unittest.SkipTest("already at nice %d" % cls.base)
        priority.install(enabled=True, child_nice=cls.base + 5)

    def test_daemon_is_never_lowered(self):
        if os.geteuid() != 0:   # not root: the boost is refused, no harm
            self.assertEqual(os.getpriority(os.PRIO_PROCESS, 0), self.base)

    def test_helpers_keep_the_daemons_priority(self):
        self.assertEqual(nice_of(NICE_OF_SH), self.base)

    def test_headless_agent_starts_at_child_nice(self):
        self.assertEqual(nice_of(NICE_OF_SH, preexec_fn=priority.as_agent),
                         self.base + 5)

    def test_chain_runs_both(self):
        def mark():
            os.environ["AR_MARK"] = "ran"
        out = subprocess.run(
            ["/bin/sh", "-c", 'echo "$AR_MARK"; ps -o ni= -p $$'],
            capture_output=True, check=True,
            preexec_fn=priority.chain(mark)).stdout.split()
        self.assertEqual(out, [b"ran", str(self.base + 5).encode()])

    def test_pane_command_lowers_itself_first(self):
        # tmux runs the pane command with `sh -c`, forked from its server.
        cmd = priority.agent_shell("exec ps -o ni= -p $$")
        self.assertTrue(cmd.startswith("renice "))
        self.assertEqual(nice_of(["/bin/sh", "-c", cmd]), self.base + 5)

    def test_disabled_leaves_pane_command_alone(self):
        try:
            priority._enabled = False
            self.assertEqual(priority.agent_shell("claude"), "claude")
        finally:
            priority._enabled = True


if __name__ == "__main__":
    unittest.main()
