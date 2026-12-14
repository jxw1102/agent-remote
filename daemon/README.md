# agentremoted — one daemon, every harness

Python 3, **stdlib only**. Serves agent sessions to Agent Remote clients
(BlackBerry, Android, web) over a token-authenticated HTTP+JSON API and
runs turns via each harness CLI.

**Preferred setup:** one process with

```json
{ "providers": ["claude", "grok", "codex", "cursor"], "port": 8473 }
```

Clients use **one profile** for that host; new session picks the harness.

## Versioning

Bump `agentremoted/__init__.py` → `__version__` **once per shippable change**
(semver patch for fixes, minor for API/cap changes). Do not micro-bump every
intermediate edit in a single feature. `/api/ping` reports the version so you
can see whether a host picked up a deploy.

**2.32.2** A session carried here from another host has a folder that
exists. A transcript opens with the folder its session was started in, and
a session begun on a Mac and continued on a Linux box still opens with the
Mac's path. The daemon handed that out as the session's folder: the row
named a folder that is not on the host, a `!` command answered "cwd not
found", Changes had nothing to measure, and a terminal started "in" it
came up in the home folder, so the agent's shell kept being reset there.
When the opening folder is not on this host, the session's folder is the
one it is filed under (Claude files a session under its launch folder's
name, which is also where its project memory is): a path the transcript
recorded there, else the folder that name stands for on disk; failing
both, the most recent folder it names that exists. Its branch is the one
last recorded in that folder, not the first machine's. Sessions started on
this host are unchanged, and a terminal already running keeps the folder
it was started in until it is restarted. Daemon only.

**2.32.0** A session can be force stopped on its host from a client.
`POST /api/sessions/<id>/reset` stops the session's running turn, closes
the daemon's terminal for it (a dead pane too), and stops Claude's own
background copy of it (`claude agents --json` to find it, `claude stop
<id>`), which otherwise refuses every resume until someone stops it on the
host. The conversation is kept. The reply says what was done
(`turn_stopped`, `terminals_closed`, `background_stopped`, `detail`).
Advertised as `session_reset`. Web and Android 1.9.72 have it under More
as "Reset on host", behind a confirmation. BlackBerry 10, iOS and the
pager do not have it yet.

**2.31.5** A session held by Claude's background agents says so. When a
session is open in `claude agents` on the host, `claude --resume` refuses
it and exits; the interactive turn used to fail with "TUI did not become
ready — screen: exit status 1". It now fails with what to do: run
`claude stop <id>` on the host, then send again. Other start failures
carry the screen's last lines as well as the exit status. Web and Android
1.9.71 show a turn's failure in the TUI view, where it was sent from, and
start a terminal from that view on any daemon that runs interactive turns.

**2.31.4** The request log leaves out share tokens too: a share link's
token is its path (`/share/<token>`, `/api/share/<token>`), and it was
logged in clear. Web and Android 1.9.68: text in the terminal can be
selected (the screen is held still while it is), with fixes from a code
review. BlackBerry 10's terminal view is not changed and was not built;
the pager has no terminal view.

**2.31.3** The request log no longer carries secrets. The API token and
the TUI hook secret travel in the URL on a few routes (links a browser
opens, event streams, the hook a terminal posts to), and the request line
went into `daemon.log` in clear. `secret=` and `token=` query values are
now written as `<redacted>`. A log written by an earlier version still
holds them: scrub or delete it.

**2.31.2** Fixes from a code review of scrollback paging. A history that
got shorter than the client last heard (tmux trimmed it, or the program
cleared it) answers with the newest page and `reset: true`, so the client
starts over instead of showing gaps or repeats. The daemon's tmux keeps
20000 lines per pane (it kept tmux's default 2000, trimmed a tenth at a
time). Web and Android 1.9.66 follow the daemon's `next` cursor, reload
after a reset, pick up lines that scrolled off while a page was loading,
keep asking when the history was empty at first, and do not fold the top
bar when a loaded page moves the scroll position.

**2.31.1** Claude's terminals have scrollback. Claude Code's fullscreen
renderer (the default on newer accounts) draws on the alternate screen, so
tmux held none of the conversation and the Live TUI had nothing to page
back through. The daemon now starts Claude with
`CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN=1`, its classic renderer, whose
output scrolls into tmux history. Terminals already running keep the
renderer they started with. `"tui_scrollback": false` in the config leaves
the choice to Claude.

**2.31.0** Terminal scrollback is read a page at a time.
`GET /api/sessions/<id>/tui/history` takes `before` (skip the newest K
history lines, the ones the client already has) and `at` (the `history`
size from the client's last reply, so lines that scroll in while it reads
do not shift the page), and answers with `next`, the `before` for the page
after. Clients used to ask for a larger window each time and got all of it
again; now each request carries one page, and the scrollback a client can
reach is no longer capped at 5000 lines. Advertised as
`tui_history_paged` (ping and `caps`). Web and Android 1.9.65 page by 200
lines as the reader reaches the top; they need this flag for scrollback.
BlackBerry 10, iOS and the pager do not show scrollback.

**2.30.1** Fixes from a code review. A job that only carries a question
from an idle terminal reports `mode: "interactive"` and refuses `/queue`
(it never drains one, so a message left there was lost). The Bypass
Permissions consent screen is recognized only as the dialog at the foot of
the pane, not when a resumed transcript quotes it. A question is no longer
withdrawn from the phone while its panel is on another page (typing an
answer, the review page), and a follow-up question's hook payload is not
wiped by the previous question's cleanup. Web and Android 1.9.62: a line
sent from the TUI view starts a terminal only when the daemon says there is
none (not while merely connecting), also after a terminal has ended.

**2.30.0** The daemon picks how a message runs. `permission_mode: "auto"`
on `POST /api/sessions/<id>/continue` types the message into the session's
terminal when it has a live one (a tmux TUI on this harness), and runs a
headless turn when it does not. Clients used to choose Interactive or
Headless per daemon, which let a headless turn start on a session whose
terminal was open: two processes on one conversation, and the terminal
never saw the headless turn. Now only one ever drives a session, so its
history cannot fork, and there is nothing to choose. The reply carries
`mode` ("interactive" | "headless") and so does every job snapshot;
`GET /api/sessions/<id>/tui?state=1` says whether a terminal is alive
without capturing it; `/api/ping` advertises `auto_exec: 1`. An explicit
`interactive` still starts a terminal for a session that has none, which
is how Web and Android 1.9.53 start one: the first line sent from the TUI
face. Their Execution setting is gone on such a daemon, and Chat says so
once if a session's terminal has gone and a message ran headless.
BlackBerry 10, iOS and the pager keep their Execution setting and the
explicit modes (deferred: not built on this machine).

**2.29.0** The terminal's scrollback. A Live TUI frame is the visible
screen only; what scrolled off its top was out of reach from a client.
`GET /api/sessions/<id>/tui/history?lines=N[&ansi=1]` returns the newest N
lines of the pane's tmux history (oldest first, up to 5000), the lines just
above the screen, with `history` (all the scrollback tmux holds) and
`more`. `/api/ping` advertises `tui_history: 1`. Web and Android 1.9.18
fetch it when the terminal is scrolled to its top, 200 lines more each
time, and keep it joined to the screen as new output scrolls off.

**2.28.3** The question watcher publishes only the panel that is on
screen. A question already answered left its footer and options in the
scrollback, and the watcher published them again as a new card; it now needs
the panel to be live. The hook's copy of a question is used only while its
labels match the panel on screen, and is dropped once that question is
answered or cancelled, so it can no longer stand in for a later panel in the
same turn (or for a permission dialog under the old footer, where a pick
from the phone would have chosen a permission option). An answer given on
the phone is thrown away as "answered on the host" only after the panel has
stayed gone for two seconds, not three quick readings. The preview box beside
the options is cut from the question's rows only from the column it starts
at, so a table in the question survives, and a "─" in a label is kept.
Web and Android 1.9.3: a session's Chat/TUI face is restored when the
daemon's capabilities arrive after the session opened (web); Android keys
the remembered face by profile and session like the web, and keys the TUI
pane on the session; both keep at most 300 remembered faces.

**2.28.2** The first interactive turn on a new host says what it is
waiting for. The first time Claude Code is started with
`--dangerously-skip-permissions` on a machine it stops on a consent screen
("WARNING: Claude Code running in Bypass Permissions mode", with "No, exit"
selected). The daemon waited 90 s and failed with "claude TUI did not become
ready" and a scrap of the screen. It now fails at once and tells the client
what to do: run `claude --dangerously-skip-permissions` on the host once and
choose "Yes, I accept". The daemon does not answer that screen itself; it
reads "you accept all responsibility", which is the host owner's to say.

**2.28.1** A question asked from a terminal reads properly on the phone.
When Claude opens AskUserQuestion in a TUI the daemon is not driving, the
pane watcher publishes it. It rebuilt the question from the screen: the last
two lines of the question, no descriptions, and for options that carry a
preview the box drawn beside them ended up inside the labels ("Uniform icon
circles   ┌────"). The watcher now sends what the PreToolUse hook delivered:
every question, whole, with descriptions. The screen is read only when there
was no hook (CodeBuddy), and the preview box is cut off the labels there.
Options carry the agent's `preview` text (a small mock-up drawn with
spaces); Web and Android 1.9.3 show it in a fixed-width box under the
option. BlackBerry, iOS and the pager ignore the field and show the label
and description as before. Also: a question answered in the terminal is
withdrawn from the clients about a second later, and answering or cancelling
a card whose panel has already gone types nothing. Such a card could stay up
for days, and its Escape or Down/Enter went into whatever the pane was doing
by then.

**2.27.0** The model belongs to the **session**, not to the client. Clients
kept one model per daemon and applied it to whichever session was open, so
the picker showed a model the open session was not running on and changing
it moved every other session too. The session list already reported the
model each session last ran on (`model`); the missing half was a model
*chosen* for a session, which no transcript can know yet.
`POST /api/sessions/<id>/options` with `{"model": …}` (and/or `"effort"`)
pins one, `""`/`"default"`/`"auto"` clears it, and the pin comes back on
every session row as `model_pinned` so the pick made on the phone is what
the web shows before any turn has run. `/api/sessions/<id>/continue` uses
the pin over whatever the client sent. Pins live in
`~/.agentremoted/session-prefs.json`, follow a session whose id the harness
re-mints on resume, and are capped at 500. `--model` is a *launch*
argument, so an interactive session's live TUI is relaunched (resuming, so
the conversation survives) when a pinned model no longer matches the one it
started on — only ever for a pin, never for a client default that happens
to differ. `/api/ping` advertises `session_options`.

**2.26.0** Changes answers a second question: **what did this turn do?**
`GET /api/sessions/<id>/changes?scope=turn` diffs two snapshots taken in a
shadow repository beside the folder (`~/.agentremoted/shadow/<key>`), so it
works in a folder that was never `git init`-ed, and in a repository it no
longer drowns one turn in ten turns of uncommitted work. The snapshot is
taken as the turn starts, costs one `git add -A` (half a second on a
400-file tree, less once warm), and honours the folder's own `.gitignore`
— or a built-in list of generated directories where there is none. Nothing
is written into the work tree and the project's own git is never touched:
different git dir, so its index is never locked, HEAD never moves, and
there are no commits to author or sign. `/api/ping` advertises
`changes_turn`. Folders the size of `$HOME` are refused, and one that takes
longer than six seconds to walk is left unmarked rather than holding up the
turn.

**2.25.2** The two lines of work meet. 2.20.5-2.20.12 and 2.21.0-2.25.1
were developed side by side from 2.20.4 and both are in from here: the
session vocabulary, pushed Live TUI, `sessions_rev`, the Changes pane and
the daemon menu on one side; Codex names, Codex fork chains, search that
finds things and the trust dialog on the other. Nothing below this line was
dropped — the entries are ordered by version, not by the day they landed.

**2.25.1** Second review pass. The transcript scan takes its file size after
it holds the session's lock, not before: a request that waited for another's
scan carried a stale size, read it as "the file got shorter" and scanned the
whole transcript again, once per waiter. The Live TUI stream watches at the
fast rate only for two seconds after a key into that session's pane; a pane
that redraws by itself (a spinner) is watched at the warm rate, and a key in
one session no longer wakes every other session's streams. On a
multi-harness daemon the polled frame, stream and key routes use the
remembered scope check instead of looking the session up on every request.
`/api/ping` reports `changes: false` to isolated guests, who always got 403
from the route. The Changes diff is read up to its cap and git is stopped
there, instead of being read whole and cut down; reading untracked files
stops after eight seconds. Web: a commit or push result is no longer dropped
(leaving "Running…") when the pane reloads meanwhile; with one daemon on and
one off, a failing daemon's error is shown again. Web and Android 1.7.15: a
failed commit keeps its message. Android: the Execution chip and the send
path follow the open session's harness, as on the web; after following a
reply taller than the screen, the next row does not pull the reader off it.

**2.25.0** Changes, after review. `GET /api/sessions/<id>/changes` now
shows files git does not track yet as a diff against nothing, with their line
counts (up to 40 files of 200 KB each): a client's Commit stages everything,
so a new file must be reviewable too. `can_publish` says whether "publish this
branch" makes sense (a real branch with commits, no upstream, an `origin`);
clients offered it on a detached HEAD and in repositories with no remote. A
`git status` that times out or fails is a 504 with the reason, where it used
to be reported as "not a git repository". The transcript scan of 2.24.1
re-checks the bytes before its saved offset, so a transcript rewound in
place and regrown is scanned from the top rather than from a stale offset.
Correction to the 2.24.0 note below: external diff drivers, textconv and
fsmonitor are off, but clean filters named by the repository (git-lfs,
git-crypt) still run, as they do for any `git status` there; without them
every filtered file would read as modified. Web and Android 1.7.10: lines
that start `---` or `+++` inside a hunk are shown as removed or added (they
were dimmed as file names); Web: a git command's output is not shown under
another session. Changes is on Web and Android; BlackBerry 10 and the pager
do not show it (deferred: neither has a view that fits a diff, and neither
is built in this tree's CI).

Clients, no daemon change: on Web and Android 1.9.2 the Live TUI is no
longer a layer over the session but one of the session window's two faces,
Chat and TUI, picked with a switch in the session bar and remembered per
session. BlackBerry 10 and iOS still open it as a sheet over the session
(deferred: neither is built on this machine, so the change could not be
checked there).

**2.24.1** A long transcript no longer stalls the daemon. Finding a
session's title source re-read the whole transcript whenever the file had
changed, with no limit on how many requests did so at once. On a 245 MB
transcript of a session that was still working, a client polling
`GET /api/sessions/<id>/tui` (which looked the session up on every frame)
piled up 800 threads each parsing the file, and the daemon stopped answering.
Now the scan reads only what was appended since the last look, one reader per
session at a time, and the Live TUI routes remember for a minute whether the
caller may see the pane. Web: the polled Live TUI fallback sends one request
at a time, and goes back to the pushed stream ten seconds after a refusal
instead of polling for as long as the pane is open. Covered by
`tests/scan_session_test.py`.

**2.24.0** Changes: what differs from the last commit in a session's folder.
`GET /api/sessions/<id>/changes` returns the branch (with upstream, ahead and
behind), each changed file with its status and added/removed line counts, and
the diff against `HEAD` (staged and unstaged together, capped at 400 KB with
`truncated`). `{"repo": false}` when the folder is not a git work tree.
Read-only: git runs with a fixed argument list and with external diff
drivers, textconv filters and fsmonitor switched off (clean filters still
run, see 2.25.0). Not available to
isolated guest accounts. `/api/ping` advertises `changes: true`. Covered by
`tests/changes_test.py`.

**2.23.0** One vocabulary for session states. `/api/ping` carries `states`:
the four focus states in urgency order, each with its `label`, a `role`
(`attention`, `danger`, `ok`, `dim`) and a `color` / `color_light` (empty for
"no state colour"). Clients had each chosen their own words and colours for
"this session is waiting on you". Web and Android read it; the others keep
their built-in values, which `tests/vocabulary_test.py` checks against the
daemon's. The same test pins palettes and states to
`tests/fixtures/vocabulary.json`, so a colour or label cannot change by
accident.

**2.22.0** The Live TUI is pushed, not polled. Clients asked for the pane
every 400 ms, so a keystroke was echoed up to 400 ms plus a round trip late
however fast the link was. `GET /sse/sessions/<id>/tui[?ansi=1]` now streams
the same frame the moment the pane changes (measured: about 50 ms from key to
echo on the host). The daemon looks at the pane every 40 ms right after a key
or a change, eases to 120 ms and then 350 ms while it sits still, and a key
sent through `…/tui/keys` wakes every open stream at once. With no TUI yet the
stream says so and picks the pane up when one is launched, without a
reconnect. `POST …/tui/keys` also takes `{"events": [{"text"}|{"keys"}, …]}`:
ordered typing in one request, so a client can send whatever was pressed
during its last round trip as one. A frame costs one tmux call instead of two
and a key no longer runs a capture per harness plus an "is it alive" call
before it is sent. `/api/ping` advertises `tui_stream: 1` (also in `caps`).
The polled route is unchanged; BlackBerry, iOS and the pager still use it.
Covered by `tests/tui_stream_test.py`.

**2.21.0** New sessions show up on every client without a refresh. The
status stream (`/sse/status`, `/ws/status`) carries `sessions_rev`, which
goes up when a session is created or removed anywhere on the host - its own
TUI, another phone, a headless turn - and clients re-list when it changes.
One shared watcher fingerprints each store's per-project session counts at
most every 2 s, so N connected clients cost one scan. Guests get a watcher
over their own harness home. New capability `session_events` on every
provider.
**2.20.13** An interactive Claude turn in a folder Claude has never trusted
starts. Claude Code 2.1.3xx lists "No, exit" first on its folder-trust
dialog, so the blind Enter that dismisses startup screens picked it and the
TUI quit with "exit status 1". The daemon now moves onto "Yes, I trust this
folder" before confirming. Also: a Cursor chat whose project folder was
renamed or moved is found again - the transcript is read from whichever
project dir holds the newest copy, and its working folder is taken from a
path that still exists instead of the stale one in meta.json.
(Shipped on the other line as 2.20.5, which was already taken by the
Codex preview fix; renumbered here so both survive.)

**2.20.12** A Codex session that Codex forked keeps going in the clients.
Codex does not grow one thread forever: its own rewind, and the fresh
thread it opens when a conversation outgrows the context window, both start
a NEW thread id whose rollout head records `forked_from_id` and the ordinal
it forked at. The tmux pane keeps running and the person keeps typing into
the same window, so nothing about it looks like a new session — but every
line from the fork on lands in a rollout the daemon was not reading, and
the transcript froze at the fork while the Live TUI went on showing work
(session 01a1ee30, stuck two days behind its own pane). A session is now
the whole chain: the transcript runs through it, the list shows what the
tip is saying and hides the continuation's duplicate row, a search hit
inside one is reported against the row you can open, and a rewind cuts the
rollout the session is actually writing to. A fork Codex took to *branch* —
the parent kept talking afterwards — is still a session of its own, and a
fork at ordinal 0 is a spawned sub-agent, never a continuation.

**2.20.11** Codex sessions are listed under the name Codex gave them.
Codex summarises a thread into `threads.name` ("Diagnose Android app
crashes") a turn or two in; the daemon was reading `threads.title`, which
only ever holds the raw opening message — the same bytes as `preview`. The
name is used when there is one, and is searched before anything else. A
thread Codex never named (older CLI) still falls back to the opening
message, and a manual rename still outranks both.

**2.20.10** A session stops asking for an answer once the question is
answered. The PreToolUse hook announces an AskUserQuestion, but only a turn
the daemon itself was running ever cleared it, so a question answered in the
terminal with no such turn left the card on "needs answer" for good (session
46c2870a). It is now cleared when the turn stops or the session ends, and a
question that survives either — a lost hook — is believed only while its
panel is actually on the pane.

**2.20.9** One prompt can no longer become two sessions. A repeat of
`POST /api/sessions/new` with the same account, harness, folder and prompt
within ten seconds answers with the job already running instead of starting a
second agent; a repeat arriving while the first is still launching waits for
its job id. The web client also keeps a modal's buttons dead while its action
is in flight, which is how one "Start" tap became two (codex sessions
01a1e3ad-4265 and -468a, 1.03s apart).

**2.20.8** Search finds a session by its renamed title and by words
anywhere in a Claude transcript. A rename made in a client lives only in the
daemon's focus store, which search never read; and body search read only the
first 384 KB and last 192 KB of each transcript, so the middle of a long
session (a 99 MB one: mentions between 6 and 94 MB) could never match. The
whole file is now scanned as bytes, and only lines holding the term are
parsed: a miss over 1.3 GB of transcripts takes under a second.

**2.20.7** A Claude session whose turn ended with a background shell still
running (a copy, a build, a `run_in_background` command) counts as working
until the shell exits, since Claude Code picks the conversation up again by
itself then. The banner says "background shell running".

**2.20.6** A session's links to files in the host's `~/Public` open on
the phone, not only links inside its working folder. Agents leave builds and
diagrams there. The other rules still hold: the transcript must link the
file, credential folders are refused, and only regular files are served.

**2.20.5** The session list previews a Codex session's latest message, as
it does for the other harnesses. It used Codex's own `preview` column, which
is the opening prompt and never changes; the daemon now reads the newest
message from the end of the rollout (cached on its size and mtime).

**2.20.4** A new Codex session whose TUI dies at startup is retried. A
fresh codex TUI can exit about a second after it starts (its handshake with
codex's shared app server fails), after it has already drawn its input box,
so the prompt went to a pane that was gone: no thread, nothing in the
session list, and only "exited mid-turn" on the job. When the TUI dies
before the prompt reached codex, the daemon now starts a new TUI and sends
the prompt once more.

**2.20.3** A Codex, Cursor or Copilot turn that you typed into no longer
shows "working" after it ends. Each message typed into a running turn made
the job wait for one more turn, but Codex steers some of those messages into
the turn already running, so no extra turn ever came. Now, when a turn ends,
the daemon waits up to 10 s for a follow-up turn to start, and ends the job
if none does.

**2.20.2** `/rewind` works from a Codex Live TUI. Codex's own TUI has no
`/rewind` and answered "Unrecognized command", so a `/rewind [N]` line sent
from the Live TUI line box (web, Android, BlackBerry) now runs the daemon's
rewind, the same job the composer's `/rewind` starts, queued behind a running
turn. Claude and Grok TUIs keep their own `/rewind`.

**2.20.1** A new Codex session binds to the thread it created. A fresh
Codex TUI does not say which thread it made, so the daemon finds it on disk;
it used to take the most recently modified rollout in the folder and read
`session_meta.session_id`, which for a subagent is its parent's id. A new
session started next to a busy one was bound to that older session: clients
showed its frozen transcript while the live TUI wrote somewhere else. Binding
now takes only a top-level thread created after the launch, by its own `id`,
and never one another TUI already owns.

**2.20.0** Links to host files open. Codex answers with links to bare
absolute paths - `[findings.txt](/Users/me/proj/out/findings.txt:12)` - and a
client resolved them against its own origin, so on the hosted web client the
link pointed at the static web host and 404'd, and on Android it went to a
browser that had no such file. `GET /api/sessions/<id>/file?path=<abs path>`
now serves the file, read-only, and is deliberately not a file browser: the
path must be linked in one of the session's assistant messages, must resolve
(symlinks included) inside the session's working folder, must cross no
credential folder (`.ssh`, `.agentremoted`, `.aws`, `.gnupg`, ...) or name
(`.env`, `.netrc`, `id_*` keys), and must be a regular file of at most 10 MB.
Every refusal is the same 404, so the endpoint cannot be used to probe what
exists on the host. HTML and SVG go out as `text/plain` with `nosniff` and a
sandbox CSP, so nothing opened from a link can run script in the client's
origin. Ping advertises `linked_files: true`. Web opens text in a viewer
with the linked line marked, images inline, PDFs in a tab and anything else
as a download; Android 1.7.1 shows text and images in a dialog. BlackBerry
paints links without making them tappable and the pager draws no links, so
neither has a dead link to fix. Public share pages still do not serve files.

**2.19.4** A session waiting on background agents reads as working
again. Claude now pins a manager view to the bottom of the pane - the status
bar, `⏺ main`, and one row per background agent - and the daemon decided
"still working" by scanning a fixed tail of that pane. The chrome grew with
the agent count and pushed the turn-state line out of the window: with three
agents, "Waiting for 3 background agents to finish" sat nine rows up and was
never seen, so no synthetic row reached /ws/status and clients showed the
session as finished while it worked. A tall agent list hid "esc to interrupt"
the same way, so a session actively generating could read as idle too. The
input box is now the anchor - everything from its opening rule down is
chrome, the turn line sits just above it - which also keeps a stale wait line
in the scrollback from pinning the pulse on. The crash watchdog read the
same kind of fixed window and had the same hole, with worse consequences:
seven agents push the input box and the status bar out of its 8 rows, so a
healthy session one quiet moment from a transcript write looked crashed, and
the watchdog kills a crashed TUI and fails the turn. It is anchored now too.
Underneath all of it was a duplicate method: `_pane_tail` was defined twice
in one class, so the 20-row window added in August to fix the first version
of this never ran, shadowed by the 6-row diagnostics helper below it. The
test suite now fails on any method defined twice in a class.

**2.19.3** The Usage sheet drops CodeBuddy and DeepSeek. Neither
harness publishes a subscription quota - no `/usage` command, no limits
endpoint, nothing on disk - so DeepSeek only ever contributed a section
reading "not supported" and CodeBuddy contributed token counts summed out of
its own transcripts, which answer a different question than "how much of my
plan is left". Both were rows the reader had to scroll past to reach the
harnesses that do report. CodeBuddy's `can_show_usage` is now false and its
`usage()` is gone; `/api/usage` leaves out any harness that reports none, so
no client draws a row for it. Clients need no rebuild: web, Android,
BlackBerry and the pager all render whatever sections the daemon sends.

**2.19.2** A compacted session shows its whole history again. A Claude
Code transcript is a tree walked from the newest message up through
`parentUuid`, which is how /rewind's abandoned turns stay hidden - but
/compact writes its summary as a NEW ROOT, so one file holds several
unconnected trees. The walk dead-ended at the newest root and everything
before the last compaction became unreachable: a 13 MB session with 224
messages arrived as 5, and since clients offer "load earlier messages" only
when an earlier page exists, there was no way to ask for the rest. The walk
now stitches a mid-file dead end to the last message written before it and
carries on. Rewind is unaffected (it reparents onto a node still in the
file, so its chain never dead-ends). Measured over the 40 most recent
sessions: 17 were truncated, none lost a message, and every one that gained
had been compacted.

**2.19.1** A line typed into Live TUI reaches Codex as a line. The text
field sends `{text, keys:["Enter"]}` in one request, and Codex decides what
is a paste by timing: the Enter arrived in the same input burst as the text,
so it was read as part of the pasted block and became a newline in the
composer. The message sat there fully typed and unsent, waiting for a human
to press Enter - on Codex only; Claude submits it either way. The keys now
wait `live_tui.TEXT_SETTLE_S` behind the text so they arrive as keys. Fixed
for every client at once, since they all post the same request.

**2.19.0** A stalled Codex goal can be nudged. A codex thread with a goal
restarts itself after every turn - until it does not, and then it sits at an
idle prompt with work left, which from a phone looks exactly like finished.
`GET /api/goals` lists every thread with a goal (objective, status, the
counters, and what the daemon has done about it); `POST /api/goals/watch`
{session_id, on} enrols one. A watched thread whose goal is still active,
whose TUI is alive and idle, and whose rollout has gone quiet for five
minutes gets `/goal resume` typed into it. Guards: a three-minute cooldown,
and three resumes that move the goal's own token counter by nothing make the
daemon stop and say so (switching the watch off and on again clears that).
Enrolment is always a human act - resuming spends the user's tokens.
Advertised as the `goal_watch` capability; web, Android and BlackBerry each
show the objective and the switch.

**2.18.5** BlackBerry: the Ctrl hold button no longer stops the app from
starting. The first version declared a `readonly property` on the Button,
which the BB10 QML engine rejects ("Readonly not yet supported") - the whole
Live TUI sheet then failed to load and the app refused to start. The armed
state is now carried by the button label and a hint line.

**2.18.4** Questions show their body. The clients paint a question body
from its rich blocks, and the daemon sent only the plain string, so the
BlackBerry sheet showed a header and the options but no question. Every
question payload (Claude/CodeBuddy asks, CodeBuddy permission panels, Cursor
asks) now carries blocks. Grok's already did.

**2.18.3** Questions in panes the daemon is not driving reach the phone.
A question or permission dialog can appear in a TUI the daemon only adopted -
the human typed in a terminal, or the turn ended while the panel was up - and
the turn loop only watches panes it drives, so the CLI sat blocked and no
client ever saw it. A pane watcher now polls those panes and publishes what
it finds as a job (no turn), which is exactly what clients already poll and
answer. Separately, CodeBuddy's tool arguments are a JSON string whose
"questions" is itself a JSON string; unfolded, the question never reached the
phone at all.

**2.18.2** A CodeBuddy session's model is no longer "default". The ptc
`function_call` records carry `providerData.model`; folding them now keeps it
on the record, so sessions whose assistant text omits the model still report
the real one. Android and the web picker also prefer the open session's
model over the first list entry when the profile has no explicit choice.

**2.18.1** The Windows installer enables the harnesses it finds. `-Provider`
was only ever a seed for `config.json`, but defaulting it to claude enabled
a CLI a fresh box may not have. Without the flag the script now detects
claude/grok/codex/cursor-agent/copilot/codebuddy/dsh on PATH and writes that
list, falling back to claude when nothing is found.

**2.18.0** Provider colours come from the daemon. /api/ping now carries a
`palette` per provider (single mount) and `palettes` + `provider_details.*.
palette` (multi), and /api/share/<token> carries one for the share page.
Clients use it and fall back to their built-in palette when it is absent:
web and the share page merge it into PROVIDERS at ping time, BlackBerry's
theme getters consult it (ProviderPalette stays the fallback), and the pager
remembers `palettes[provider].accent`. Android still renders its built-in
Accent enum (identical values) until its theme layer is data-driven.

**2.17.1** Codex wears indigo (#484cf4) instead of teal, with matching
heading/inline variants on web, Android, BlackBerry and the pager.

**2.17.0** Windows. The daemon runs on Windows for headless turns: process
groups become CREATE_NEW_PROCESS_GROUP, os.killpg/SIGKILL become taskkill /T
(procutil.py), npm CLIs are routed through cmd.exe because CreateProcess
cannot run .cmd shims, guest isolation (chroot/bind mounts) stays off, and
`scripts/install-windows.ps1` registers a logon task with restart-on-failure
(no admin). Interactive / Live TUI stays POSIX-only — it needs tmux — and the
capabilities already report it off, so clients fall back to the transcript.

**2.16.8** CodeBuddy's AskUserQuestion panel survives. The panel exists only
in the pane (the transcript line is written after the answer), so the turn
looked frozen and the 20s crash watchdog killed the TUI while a question was
on screen. The panel is parsed from the pane (anchored on its footer, so
scrollback cannot confuse it), lifted onto the phone, and a visible panel
counts as life for the watchdog.

**2.16.7** Grok with no subscription says so. /usage prints nothing at all
in that state (no splash either), so the sheet blamed parsing. Empty output
now reads "no active subscription", and the upgrade splash is recognised
too.

**2.16.6** Usage sheet: no-subscription Grok, big Cursor spend, CodeBuddy
stats. When the Grok account has no subscription, /usage prints nothing and
the TUI parks on the upgrade splash — the sheet now says "No active Grok
subscription" instead of "could not read". A spend-only Cursor row (no plan
limit) headlines the amount ("$38.39 used this cycle") with emphasis=value,
which web, Android and BlackBerry draw large instead of tucking it in the
dim footer. CodeBuddy now reports usage: no quota endpoint exists, so the
runner aggregates its own transcripts (tokens per model from
providerData.usage) into Today / last 7 days / models / activity rows.

**2.16.5** Pasted clipboard content reads as the text, not the wrapper.
Claude Code journals pastes as `<pasted_content [id="…"]>…</pasted_content …>`;
the user-text cleaner kept the tags, so transcripts showed them above every
pasted prompt. Both tag forms are stripped, the pasted text is kept.

**2.16.4** The title generator's own sessions stop appearing as projects.
Titles are made by a one-shot CLI run in `~/.agentremoted/titler`; every
harness journals that run like any session, and the CodeBuddy store listed
them (Claude titles in-process, grok/copilot/cursor already filtered). The
store now drops titler-cwd sessions from projects, the session list and
search.

**2.16.3** Cursor's questions reach the phone. The interactive TUI asks
through a pane panel ("Question 1 of 1", `› [ ] Tabs`, Space/Enter) that
appears in neither the stream-json nor the transcript, so it was never
lifted. The Cursor manager now parses that panel, sends it to the phone as a
question (multi-question sets advance one Enter at a time) and keys the pick
back. Headless `cursor-agent --print` answers "skipped" by design; that path
now surfaces the ask as a transcript note instead of dropping it.

**2.16.2** CodeBuddy permission dialogs reach the phone again. CodeBuddy
leaves a blank line between "Do you want to proceed…?" and the numbered
options, and the pane parser counted the tail from the question line — it
landed on option 3, decided the dialog was stale, and never lifted it. The
turn then looked frozen and was killed as "crashed mid-turn" after 20s. The
tail is now counted from the last option matched, and a live permission wait
counts as life for the crash watchdog.

**2.16.1** Harness noise stops leaking into transcripts and the status
strip. The hint line and "not user input" banner that trail a
`<task-notification>` block are no longer shown as user prompts (also when
quoted back with no tags around them), and CodeBuddy's non-blocking
notifications (`auth_success`, `agent_completed`) no longer claim the banner —
only permission/idle prompts do.

**2.16.0** CodeBuddy sessions written by the `ptc` agent render again.
CodeBuddy's older CLI wrote Claude-shaped JSONL; the current `ptc` host
writes Codex-shaped records (`message` / `reasoning` / `function_call` /
`function_call_result`, epoch-ms timestamps, `id`/`parentId`). The store now
folds those into the Claude shape record by record, so the session list,
transcripts, steps, search and `/rewind` work on both shapes. The CodeBuddy
brand accent is also green (`#58c08b`) on every client.

**2.14.4** Auth health stops crying wolf. Copilot CLI 1.0.9x keeps its
token in the macOS Keychain instead of `~/.copilot/config.json`, so a
signed-in user (`lastLoggedInUser` / `loggedInUsers`) now reports `ok`
rather than "missing". A Codex `auth.json` with an expired access token but a
refresh token is also `ok`, since `codex` refreshes it on the next turn.

**2.15.0** Tencent CodeBuddy Code (`codebuddy`, alias `cbc`) as a seventh
harness. Add `"codebuddy"` to `providers`. Sessions are Claude-shaped JSONL
under `~/.codebuddy/projects/<cwd>/<id>.jsonl` (override with `codebuddy_home`
/ `CODEBUDDY_CONFIG_DIR`). Headless turns run
`codebuddy -p … --output-format stream-json --verbose --dangerously-skip-permissions --permission-mode bypassPermissions`;
a continuation passes `--resume <uuid>`. The model picker reads the ids from
`codebuddy --help` (aliases such as `default-model`, plus the concrete ids
that build lists). Effort maps to `--effort` (`low` … `max`). `/rewind N`
cuts the JSONL at the Nth-last human message, the same way Claude does.
Login is `CODEBUDDY_API_KEY`, `CODEBUDDY_AUTH_TOKEN`, settings `apiKeyHelper`,
or the CLI auth file under `CodeBuddyExtension`. When `tmux` is installed,
Interactive mode drives the real TUI (`cbc-*` on the private socket) and
Live TUI can capture that pane. The daemon accepts the folder-trust dialog
(this folder only) and stops on the login picker instead of opening a
browser. Headless turns still have no phone permission prompt:
HIGH/CRITICAL checks can block until the job timeout. Plan mode is passed
through without `-y`. New config keys: `codebuddy_bin`, `codebuddy_home`,
`codebuddy_flags`, `codebuddy_default_cwd`, `codebuddy_env`. Covered by
`tests/codebuddy_test.py`.

**2.14.3** The client timing log is gone. `POST /api/clientlog` used to
append phones' transcript-load timings to `~/.agentremoted/client-timing.log`
for off-device analysis; nothing has posted to it since the August builds,
so the endpoint and the file are removed (delete any old copy by hand).

**2.14.2** Large downloads. Drop downloads were capped at 64 MB
(`max_drop_mb`) because the daemon read the whole file into memory before
sending it, and every client held the whole reply in memory too. The body now
streams from disk in 256 KB pieces, the cap defaults to none (`0`; a positive
`max_drop_mb` still caps), and a file honours `Range` with `206` plus an
`ETag` checked through `If-Range`, so a client that loses the link resumes
where it stopped. Ping advertises `drop_range: true` and `max_drop_mb`. A
zipped folder is rebuilt per request, so it is not resumable
(`Accept-Ranges: none`). Web, Android 1.5.2 and BlackBerry 3.2.11 write to
disk as bytes arrive, use an idle timeout instead of a total one, and resume.

**2.14.1** Large attachments. The upload cap goes from 16 MB to 256 MB
(`max_upload_mb`, advertised on `/api/ping`), and chunked uploads are
assembled by streaming the parts to disk instead of joining them in memory,
so a big file is safe on a small VPS. Android never managed a chunked upload
at all: it treated the daemon's "chunk received, more to come" reply (no
`path` yet) as a failure, so every file over one 512 KB chunk died after the
first chunk. Android 1.5.1 accepts that reply; BlackBerry now uses the
daemon's advertised cap instead of a hardcoded 16 MB and reads each chunk
from the file as it is sent.

**2.14.0** GitHub Copilot (`copilot`) as a sixth harness. Add `"copilot"` to
`providers`. Sessions are read from `~/.copilot/session-state/<id>/`
(`workspace.yaml` for cwd, name and timestamps; `events.jsonl` for the
conversation and its tool calls, which also drive process view). Headless
turns run `copilot -p … --output-format json --allow-all-tools`; a new turn
passes `--session-id <uuid>` so the daemon knows the id before the CLI starts,
a continuation passes `--resume <uuid>`. The model picker offers `auto` plus
every model this host's own Copilot history has used, and effort maps to
`--reasoning-effort`. Interactive mode drives the real TUI in tmux (`cop-*`,
`copilot-tuis.json`), answers the one-time folder-trust dialog, and ends a
turn when an assistant message with no tool requests is followed by
`assistant.turn_end`; Live TUI works unchanged. `/rewind N` cuts
`events.jsonl` at the Nth-last prompt (verified: a resumed session forgets the
dropped turn). Usage is the seat's premium-request allowance from
`api.github.com/copilot_internal/user`, read with the CLI's own login token.
New config keys: `copilot_bin`, `copilot_home`, `copilot_flags`,
`copilot_env`. Covered by `tests/copilot_test.py`.

**2.13.0** The Live TUI takes a whole keyboard. `POST …/tui/keys` used to
understand one fixed list (Esc / Enter / Tab / arrows / a few Ctrl letters),
so a client had no way to send the chords a terminal agent is actually driven
by. Key names now compose: `Shift+Tab` (→ tmux `BTab`, the permission-mode
cycle), `Ctrl+O`, `Alt+b`, `Ctrl+Alt+k`, `Shift+Up`, `F1`–`F12`, `Ctrl+Space`,
`Ctrl+_`, and the tmux dash spellings (`C-o`, `M-x`). Shift on a letter is the
capital, and `Shift+Enter` is sent as ESC CR — the same sequence
`claude /terminal-setup` binds it to — so it makes a newline instead of
submitting. Everything the old clients send still maps. `/api/ping` advertises
`tui_keys: 2` (also inside `caps`) so a client can tell before it binds.

The host pane is **120 columns**, not 220: nothing rendered 220 comfortably,
and reflowing it into a phone-width pane turned the box drawing into confetti.
`GET …/tui` now reports the real `cols`, so a client can size its font to fit
the grid instead of guessing, and the blank rows below the last drawn line are
trimmed — a 15-row conversation in a 50-row window no longer arrives with 35
empty rows for every client to scroll past. Covered by `tests/tui_keys_test.py`.
Existing TUIs keep the width they were launched with; new ones get 120.

**2.12.2** HTTPS no longer stops the daemon dead. The listening socket was
TLS-wrapped, so every handshake ran inside `serve_forever`'s thread with no
timeout: a port scanner that connected and never finished its ClientHello
parked the accept loop forever, the listen queue filled, and the host went
dark while systemd still called it active (public host, 2026-09-23 — nothing
served for three hours; py-spy found MainThread in `ssl.do_handshake` under
`get_request`). The socket stays plain now; each connection is wrapped with
the handshake deferred and performed in its own worker thread under a 15 s
timeout. Dropped-connection tracebacks (resets, timeouts, bad handshakes) log
at debug instead of a stack trace apiece. Covered by `tests/tls_accept_test.py`.

**2.12.1** Usage buckets may carry `"show_bar": false`. Cursor Enterprise
seats report spend for the billing cycle, not a share of a limit, so the
bucket has no meaningful percentage; the daemon marks it and every client
(web, Android, BlackBerry, iOS, LILYGO) renders the row without a bar or a
"0%" label. Absent means true, so older clients keep drawing bars.

**2.12.0** Cursor Live TUI. Interactive turns now run the real Cursor Agent
terminal in a detached tmux session, with preallocated chat IDs, restart
adoption, transcript-driven completion, mid-turn input, ANSI/plain pane
capture, direct key injection, model selection, guest isolation, and idle
fleet eviction. Requires `tmux`; otherwise Cursor remains headless-only.
**2.11.0** Cursor rewind and usage. `/rewind N` moves the chat's
content-addressed `store.db` root to the last complete snapshot before the
dropped prompt, trims the display transcript, and keeps `.rewind-bak`
backups; files changed by the agent are not restored. `/api/usage` reads the
local Cursor login token (macOS Keychain, Linux Secret Service, IDE state DB,
or `CURSOR_ACCESS_TOKEN`) and maps Cursor's dashboard plan/spend data into the
shared Usage sheet.
**2.10.0** Cursor Agent (`cursor-agent`) as a fifth harness: headless
`--print --output-format stream-json`, sessions from `~/.cursor/chats` +
agent-transcripts. Add `"cursor"` to `providers`. No Live TUI. Phone turns
pass `--force --trust`.
**2.9.2** Inbox: BB10 Qt 4.8 `QUrl(QString)` re-encodes an already
percent-encoded path (`%E6` → `%25E6`), so a Chinese filename 404'd. The
daemon now unquotes until stable (still basename-confined), and the BB10
client builds drop URLs with `QUrl::fromEncoded`.
**2.9.1** Inbox download of non-ASCII filenames. `X-Drop-Name` is an HTTP/1
header (latin-1), so a Chinese name used to 500 the whole transfer. The header
is now percent-encoded UTF-8 when needed, and `Content-Disposition` carries
RFC 5987 `filename*`. Android, BlackBerry, and iOS unquote it so the saved
file keeps the original name.
**2.9.0** Permission dialogs reach the clients. Interactive mode runs the
TUI with `--permission-mode bypassPermissions`, which was assumed to remove
prompts; it does not. A `Read()` deny rule arms the static Bash guards
(`cd-compound-read` / `-write` / `-redirect`), and commands whose arguments
cannot be analysed statically ask regardless, so a turn could sit blocked on
a Yes/No with nobody at the pane. There is no hook for these, so the pane is
polled ~1/s while a turn runs, parsed into a question payload
(`_permission_panel`) and published on the existing `pending_question`
channel — so the web, Android and BlackBerry clients show it with no client
change — then the pick is typed back with Down/Enter. Two guards matter: a
dialog with output below it is treated as already answered (typing there
would hit a live prompt), and an AskUserQuestion panel is skipped so the two
handlers never race for the same keystrokes. Cancel, timeout and an
unrecognised answer all send Escape, declining that one tool call instead of
wedging the TUI. Covered by `tests/permission_panel_test.py`.

**2.8.13** Guest Live TUI actually starts. Headless grok was dying with
`Operation not permitted (os error 1)` because `--cwd` canonicalizes every
parent of the guest folder (blocked `/Users/<host>`); guest jobs now rely on
Popen cwd, matching the Interactive launch. Claude guest TUI no longer waits
only on SessionStart: seed a filtered `$HOME/.claude.json` (onboarding +
oauth, never the host `projects` map) so the first-run theme/login wizard
does not block the pane; if it still appears, dismiss it and treat the idle
footer as ready. Guest tmux panes are never evicted to make room for the
host account's fleet cap.

**2.8.12** Guest HOME stubs for host-secret dirs (`.ssh`, `.Trash`, `.azure`,
`.android`, `.V2rayU`, plus `.aws` / `.gnupg` / `.kube`): empty folders in
the sandbox, never a copy of the host tree. Apps that look in ``~`` hit
the guest HOME; the jail still blocks `/Users/…/<dir>`.

**2.8.11** Guest HOME gets an empty `~/.ssh` (mode 0700). Host keys are
never copied; host `~/.ssh` stays outside the jail.

**2.8.10** Guest Claude TUI: copy `tui-plugin/agentremote-bridge` into
`<guest>/.agentremote/tui-plugin/` and pass that as `--plugin-dir`. The
host plugin sits under `~/Developer`, which deny-default `sandbox-exec`
cannot read, so SessionStart never fired and the TUI never became ready.

**2.8.9** Guest Grok TUI starts again: do not nest `grok --sandbox workspace`
inside `sandbox-exec` (canonicalize of the guest root gets EPERM and grok
refuses to launch). The daemon jail is the filesystem confinement;
`GROK_SANDBOX=off` / `--sandbox off` so a host env cannot re-enable it.

**2.8.8** Guest macOS confinement is deny-default `sandbox-exec` (imports
Apple `system.sb` so dyld/mach still work), not allow-default plus a
folder denylist. `!` / `POST /api/shell` and harness children all run
inside that jail; a missing profile fails closed instead of `cd`-only.
Guest `trusted_folders.toml` is rewritten to the guest root only (no
longer a copy of the operator's Developer trees).

**2.8.7** Guest macOS seatbelt no longer leaves the rest of `$HOME` readable:
`!` / `POST /api/shell` and sandboxed harnesses cannot list `~/.ssh` or write
outside the guest folder. The profile denies `/Users` and `/Volumes` except
the guest root (plus read-only harness install trees). Guest roots equal to
the host home are rejected.

**2.8.6** Chunked attachments: `POST /api/attachments?name=&upload_id=&index=&total=`
assembles a file from short POSTs so a Cloudflare ~100s HTTP timeout no
longer kills an 11 MB upload as a browser "Network error during upload".
Ping advertises `"chunked_upload": true` and `max_upload_mb`. Truncated
uploads no longer 500 with BrokenPipe after the tunnel cancels.

**2.8.5** Guest Grok sessions: `GET/POST /api/sessions/job:<jobid>` (and
`…/messages`, `…/continue`) resolve to the harness uuid once the job knows
it, so a client that stays on the new-session placeholder no longer 404s
"session not found" after the turn. Grok session discovery reads the guest
``<root>/.grok`` store (not the host ``~/.grok``) when ``--session-id`` is
ignored inside the sandbox.

**2.8.2** DeepSeek no longer requires you to start `dsh web` yourself: if the
configured loopback URL (`dsh_url`, default `http://127.0.0.1:3080`) already
answers `session.list`, the daemon adopts it; otherwise it starts
`dsh web --host 127.0.0.1 --port …` (log `~/.agentremoted/dsh-web.log`, pid
file so a daemon restart re-attaches). A remote `dsh_url` is adopt-only.
Set `"dsh_manage": false` to keep the old "start it yourself" behaviour.

**2.8.1** DeepSeek transcript + process view: dsh injects `<system-reminder>` /
`<task-notification>` / `<monitor-event>` blocks as user-role history events
the human never typed — the DeepSeek provider now strips them (matching the
Claude / Grok providers) so the transcript, previews, and share links only
show real user text. Process view (`?detail=steps`) is now wired to dsh's real
content-block model: tool calls live inside `assistant/message` blocks and
results arrive as `tool/result` events, so the phone shows tool_use /
tool_result / thinking rows (canonical `steps` format) and can expand truncated
bodies via `GET /api/sessions/<id>/steps/<ref>`. The live transcript stream
shows only user-visible text — dsh `reasoning` blocks no longer leak into
normal view (they stay thinking steps in process view). Sending a new prompt
while a DeepSeek turn is running now queues it behind that job instead of
starting a second concurrent dsh turn: `/api/sessions/<id>/continue` routes
into the in-flight job's queue (`running_for_session`), so a follow-up prompt
is no longer dropped with `agent-busy`.
**2.8.0** DeepSeek Harness (`dsh web`) as a fourth provider: the daemon is a
localhost client of `http://127.0.0.1:3080/api` (list / history / prompt /
cancel / models). Add `"deepseek"` to `providers`. Do not expose :3080. No
TUI / Live TUI. From 2.8.2 the daemon starts `dsh web` when it is not
already running.
**2.7.0** session share: `POST /api/sessions/<id>/share` mints a 7-day
read-only token; `GET /share/<token>` is a hosted transcript viewer (same
look as the web client) and `GET /api/share/<token>` returns that session
only. Ping advertises `"share": true`. The token is not the daemon auth
token and cannot be pointed at another session. LILYGO does not mint links.
**2.6.5** drop Inbox: skip macOS `~/Public/Drop Box` in listings; allow
recursive folder delete via `POST /api/drop/<name>/delete` (still confined to
the drop dir; Drop Box and the drop root itself are protected).
**2.6.4** process-view steps carry an optional `lang` (from file path or
body kind: `diff` / `bash` / `python` / …) so clients can syntax-highlight
Read/Write bodies and Edit diffs. Web process view uses the same tokeniser
as fenced markdown blocks.
**2.6.3** process view (`?detail=steps`) smart-formats tool bodies on the
daemon: Bash shows description + command, Edit/search_replace shows a
unified diff, Write shows path + body; results unwrap Grok
SearchReplace/Bash/ListDir envelopes to the success line or shell output
instead of dumping JSON. Unknown shapes still pretty-print. Claude, Grok
and Codex all use `agentremoted.steps.format_tool_use` /
`format_tool_result` (window + expand endpoint).
**2.6.2** live-status `tool_detail` / `phase_detail` prefer a tool's human
`description` (Bash, `run_terminal_command`, …) over the raw `command`, so
the banner stays short; falls back to command/path when description is
absent. Same key order on Claude, Grok, and Codex detail helpers.
**2.6.1** interactive TUIs move to a private tmux socket named after
`$AGENTREMOTED_HOME` (`config.tmux_socket`), the `_adopt_or_reap` reapers no
longer kill unrecognised sessions, and tmux-server creation is serialised —
three causes of `claude TUI exited mid-turn`. Adds `$AGENTREMOTED_HOME/tmux`,
a generated wrapper for reaching the fleet (`~/.agentremoted/tmux ls`).
Drop folders: `/api/drop` lists directories (`type`, `entries`) and
`GET /api/drop/<name>` zips one on the fly (temp archive, deleted after the
transfer). Process view: `?detail=steps` on
`/api/sessions/<id>/messages` attaches tool calls, results and thinking to
the messages they happened between, with `GET /api/sessions/<id>/steps/<ref>`
for the full text behind a truncated one — Claude, Grok and Codex alike
(`agentremoted/steps.py` owns the shape). Without `detail=steps` the
response is unchanged.
**2.6.0** optional scoped tokens via `$AGENTREMOTED_HOME/guests.json` (folder
isolation + harness allow-list), plus Focus: `/api/focus`, focus membership +
state tags on session rows, session rename / retitle, and `"focus": true` on
`/api/ping`. **2.5.3** adds `auth` on `/api/ping`.

| provider | sessions from | runs turns with |
|----------|---------------|-----------------|
| `claude` | `~/.claude/projects/**/*.jsonl` | `claude` (headless or interactive TUI) |
| `grok`   | `~/.grok/sessions/<group>/<id>/` | `grok` (headless or interactive TUI) |
| `codex`  | `~/.codex` state / rollouts | `codex exec` / interactive TUI |
| `deepseek` | `dsh web` `/api` on localhost (adopted or daemon-started) | `session.prompt` / `session.cancel` |
| `copilot` | `~/.copilot/session-state/<id>/events.jsonl` | `copilot -p` (headless) or interactive TUI |
| `codebuddy` | `~/.codebuddy/projects/**/*.jsonl` | `codebuddy -p` (headless) or interactive TUI |

Everything CLI-specific lives in `agentremoted/providers/`. Queue, stop,
permission bridge, and status streams are shared.

---

## Launch the daemon

### Prerequisites

- Python 3 on `PATH`
- Harness CLIs for the entries in `"providers"` on `PATH` for the same user
  that runs the daemon

### Config and token

Default home: **`~/.agentremoted`** (override with env `AGENTREMOTED_HOME`).

```bash
mkdir -p ~/.agentremoted
cp ../deploy/config.example.json ~/.agentremoted/config.json
# Trim "providers" to the CLIs you have; keep the multi shape.
```

On first run the daemon creates **`~/.agentremoted/token`**. Show it:

```bash
cd /path/to/bb10-remote/daemon
PYTHONPATH=. python3 -m agentremoted --print-token
```

Clients send that value as `X-Auth-Token`, `Authorization: Bearer …`, or
`?token=`.

### Foreground (macOS, Linux, anywhere)

```bash
cd /path/to/bb10-remote/daemon
PYTHONPATH=. python3 -m agentremoted
```

```bash
curl -s "http://127.0.0.1:8473/api/ping"
```

---

### macOS — launchd (recommended)

Script: [`scripts/install-launchd.sh`](scripts/install-launchd.sh)

```bash
cd /path/to/bb10-remote/daemon
./scripts/install-launchd.sh          # install / update + start
./scripts/install-launchd.sh --remove # stop and uninstall
```

| | Path / value |
|--|--|
| Client URL | `http://127.0.0.1:8473` |
| Token | `~/.agentremoted/token` |
| Config | `~/.agentremoted/config.json` |
| Log | `~/.agentremoted/daemon.log` |
| Label | `com.agentremoted` |

```bash
curl -s http://127.0.0.1:8473/api/ping
tail -f ~/.agentremoted/daemon.log
launchctl print "gui/$(id -u)/com.agentremoted"
launchctl kickstart -k "gui/$(id -u)/com.agentremoted"
```

---

### Windows — logon task (no admin)

Script: [`scripts/install-windows.ps1`](scripts/install-windows.ps1)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1 -Port 8473
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1 -Uninstall
```

The script enables the harnesses it finds on PATH (claude, grok, codex,
cursor-agent, copilot, codebuddy, dsh), falling back to claude when none is
found. `-Provider` exists only as a seed for `config.json` — the daemon
mounts what is listed there — and is not needed normally.

It writes `%USERPROFILE%\.agentremoted\config.json` (kept if present), a token,
and a `run-agentremoted.cmd`, then registers the `agentremoted` task at logon
with restart-on-failure. Headless turns run; **interactive / Live TUI needs
tmux**, so those capabilities are false on Windows and clients fall back to
the transcript view. Guest isolation (chroot/bind mounts) is POSIX-only.

There is no native tmux on Windows (it needs a POSIX pty; the MSYS2 binary is
not supported from a native Python). For the Live TUI, install WSL2
(`wsl --install -d Ubuntu`, reboot), then `sudo apt install tmux` and run the
Linux `install.sh` **inside** the distro — the harness CLIs must live there
too, since the daemon runs the sessions in WSL.

### Linux — systemd

#### A) Deploy script

From the repo root:

```bash
./deploy/deploy.sh user@your-host
# KEY=~/.ssh/your_key PORT=8473 PROVIDERS=claude,grok,codex ./deploy/deploy.sh user@host
# Only Grok on a VPS:  PROVIDERS=grok PORT=2096 ./deploy/deploy.sh user@host
```

Copies `daemon/` + units to **`/opt/bb10-remote`**, writes multi-shaped
`/root/.agentremoted/config.json`, enables **`agentremoted`**.

```bash
systemctl status agentremoted
journalctl -u agentremoted -f
cat /root/.agentremoted/token
curl -s http://127.0.0.1:8473/api/ping
```

#### B) Manual install

Stock unit ([`deploy/agentremoted.service`](../deploy/agentremoted.service)):

| Setting | Value |
|---------|--------|
| Code | `/opt/bb10-remote/daemon` |
| Home | `/root/.agentremoted` |
| Start | `/usr/bin/python3 -m agentremoted` |

```bash
sudo mkdir -p /opt/bb10-remote
sudo cp -a daemon deploy /opt/bb10-remote/

sudo mkdir -p /root/.agentremoted
sudo cp /opt/bb10-remote/deploy/config.example.json \
        /root/.agentremoted/config.json

sudo cp /opt/bb10-remote/deploy/agentremoted.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now agentremoted
```

**Non-root / different paths:** edit `WorkingDirectory=`,
`Environment=AGENTREMOTED_HOME=…`, `PYTHONPATH=…`, optional `User=`.

---

## Multi provider model

```json
{ "providers": ["claude", "grok", "codex", "cursor"], "port": 8473 }
```

- One client profile → host **root**
- `GET /api/ping` → `multi: true` when more than one provider, plus
  `providers` and per-harness `provider_details`
- Sessions merged; each row has `provider`
- `POST /api/sessions/new` requires `"provider": "claude"|"grok"|"codex"|"deepseek"|"cursor"|"copilot"|"codebuddy"`

Path mounts (`/claude/…`, `/grok/…`) still work. `/internal/permission` and
`/internal/hook` stay unprefixed (MCP / TUI).

If `"providers"` is empty, a single `"provider"` string is still accepted as a
fallback so an empty config can start; install scripts always write
`"providers"`.

## Execution modes

| Mode | Behaviour |
|------|-----------|
| **Interactive** | Host TUI / permission callbacks; phone can Allow/Deny and answer questions |
| **Headless** | Non-interactive CLI flags (auto-approve style) |

Exact flags are per provider under `agentremoted/providers/`. Caps from
`/api/ping` tell the UI what to offer.

## API (overview)

```
GET  /api/ping                                  liveness + provider + caps + auth (no auth token)
GET  /api/usage                                 subscription usage (when supported)
GET  /api/projects
GET  /api/sessions?project=<id>&limit=<n>
GET  /api/sessions/search?q=<text>&project=&limit=
GET  /api/sessions/<id>
GET  /api/sessions/<id>/messages?offset=&limit=[&detail=steps]
GET  /api/sessions/<id>/steps/<ref>             full text behind a truncated step
GET  /api/sessions/<id>/file?path=<abs>         a host file the session linked (2.20+)
GET  /api/sessions/<id>/changes                 working-tree changes of the session folder (2.24+)
POST /api/sessions/new {cwd?, prompt, provider?, permission_mode?, …}
POST /api/sessions/<id>/continue {prompt, permission_mode?, …}
GET  /api/jobs
GET  /api/jobs/<id>?since=<seq>
POST /api/jobs/<id>/queue {prompt}
POST /api/jobs/<id>/queue/<qid>/cancel
POST /api/jobs/<id>/stop
POST /api/jobs/<id>/permission {request_id, allow}
POST /api/jobs/<id>/input {prompt}              type a full line into interactive TUI
GET  /api/sessions/<id>/tui[?ansi=1]            Live TUI pane (plain default; ansi=1 for SGR)
GET  /sse/sessions/<id>/tui[?ansi=1]            SSE: the same frame, pushed when the pane changes
POST /api/sessions/<id>/tui/keys {keys?,text?}  key/text injection into Live TUI
                                 or {events:[…]}  ordered typing in one request (tui_stream)
POST /api/attachments
GET  /api/focus                                 focus rows only, urgency-sorted
POST /api/focus/<key>/done                      take a row out of Focus
POST /api/focus/<key>/restore                   undo done (7-day window)
POST /api/sessions/<id>/title {title}           rename ("" restores derived name)
POST /api/sessions/<id>/title/regenerate        re-derive the title (Haiku)
GET  /api/drop                                  files and folders (type=file|dir;
                                                skips macOS "Drop Box")
GET  /api/drop/<name>                           a folder downloads as <name>.zip
POST /api/drop/<name>/delete                    file or folder (recursive)
GET  /ws/status                                 {type, active, sessions_rev}
GET  /sse/status                                same frame as /ws/status
```

`sessions_rev` (capability `session_events`) is a counter that goes up when
the set of sessions changes - one started from the host TUI, another client or
a headless turn, or one removed - but not on activity inside a session. A
client keeps the last value per daemon, ignores the first frame after it
connects, and re-lists when the value changes. It restarts at 0 with the
daemon. A guest's stream counts only the guest's own sessions.

### Focus

The projects you are actually carrying, so a session you forgot about does not
sink out of a recency-sorted list. Clients treat it as a *filter* over the one
session list — same rows, same layout, plus a state tag.

Rows on `/api/sessions` gain two fields: `focus` (is this row in Focus) and
`focus_state`, one of:

| `focus_state` | meaning | what it wants |
| --- | --- | --- |
| `needs_answer` | blocked on you: an AskUserQuestion (phase `asking`), a plan approval, or a tool permission | answer it |
| `failed` | the latest turn ended in an error | look at it |
| `working` | a turn is running | nothing |
| `turn_finished` | the turn ended cleanly | decide the next step |

Tested in that order, because the states overlap — a running turn blocked on a
question is `needs_answer`, not `working`. There is deliberately no read/unread
split: whether you have opened a finished turn is not a property of the session.
`failed` reads the in-memory job list, so it is forgotten if the job is evicted
or the daemon restarts, and the row falls back to `turn_finished`.

Membership is **opt-in by human action**: a row appears only when a turn is
started, continued, typed into, or queued *through the daemon* — every one of
those handlers sits behind the auth gate. Agent-initiated traffic arrives on
`/internal/*`, which is handled before that gate, so subagents, hook posts and
permission callbacks can never enrol anything. Marking done removes the row;
the session itself is untouched and stays in the full list.

State is never stored — it is derived per request from live job state plus the
read cursor, so a tag cannot go stale. Membership, the cursor and title
overrides live in `focus.json` beside the config, shared by every client of the
daemon so Focus looks the same on web, phone, BlackBerry and the pager.
`/api/ping` reports `"focus": true`; clients gate the mode on it.

Cap `live_tui` on `/api/ping` when the harness can host a tmux TUI. With
`tui_stream: 1` a client opens `GET /sse/sessions/<id>/tui` (token in the
query, like `/sse/status`) and is sent a frame whenever the pane, its job or
its attached state changes, with a `:` keepalive every 15 s. Without it,
clients poll `GET …/tui` (~2–5 Hz). Both are plain by default, `?ansi=1` for
colour. Keys go to `POST …/tui/keys`; `{"events": [...]}` sends several
`{text}` / `{keys}` items in order with no pause between them, while
`{text, keys}` remains "a whole line, then Enter" with the settle pause.

The frame carries `cols` — the host pane width (120) — so a client can size
its font to the grid rather than reflowing it, and blank rows below the last
drawn line are already trimmed.

`keys` takes names, not bytes, and they compose:

| Form | Examples | tmux |
|------|----------|------|
| named key | `Escape` `Enter` `Tab` `Up` `PageUp` `Delete` `Space` `F7` | `Escape` `Enter` `Tab` `Up` `PPage` `DC` `Space` `F7` |
| Ctrl | `Ctrl+O` `Ctrl+C` `Ctrl+Left` `Ctrl+_` | `C-o` `C-c` `C-Left` `C-_` |
| Alt / Option | `Alt+b` `Option+Enter` | `M-b` `M-Enter` |
| Shift | `Shift+Tab` `Shift+Up` `Shift+g` | `BTab` `S-Up` `G` |
| combined | `Ctrl+Alt+k` `Ctrl+F12` | `C-M-k` `C-F12` |
| tmux spelling | `C-o` `M-x` | as given |

Shift on a letter is simply the capital, and `Shift+Enter` is sent as ESC CR
(what `claude /terminal-setup` binds it to) so it makes a newline instead of
submitting the prompt. Unknown names are dropped, never guessed. `text` is
always literal — that is the path for IME input, which no key name can carry.
`/api/ping` reports `tui_keys: 2` for this vocabulary; 1 (or absent) means the
old fixed list.

### Mid-turn resume after daemon restart

Interactive turns (tmux TUIs) survive a clean daemon restart:

1. Running job snapshots are written every few seconds to
   `~/.agentremoted/active-jobs-<provider>.json`.
2. On startup the daemon re-adopts live tmux sessions (`tuis.json` /
   `grok-tuis.json` / `codex-tuis.json`), then rehydrates those jobs and
   continues watching the same host TUI **without re-sending the prompt**.
3. Clients keep polling the same `job_id` — Live TUI and the status banner
   reconnect automatically.

Headless (`-p` / subprocess) turns cannot resume: the CLI process dies with
the old daemon. Those jobs finish as `error` with a short notice.

Use systemd `KillMode=process` (see `deploy/agentremoted.service`) so restart
does not kill the tmux server.

### Rewind

A prompt of `/rewind [N]` (N defaults to 1) never reaches the harness: the
daemon rewinds the session N user messages by editing the harness's own
session journal, then the next turn resumes from the rewound point.

* claude — the session transcript (`~/.claude/projects/…/<id>.jsonl`) is cut
  at the Nth-last human message on the active `parentUuid` branch.
* grok — the daemon appends grok's own `rewind_marker` record (the same one
  its TUI /rewind writes) to `updates.jsonl`; grok honors it on `--resume`.
* codex — the rollout JSONL is truncated at the turn boundary of the
  Nth-last `user_message`.
* copilot — `events.jsonl` is cut at the Nth-last `user.message`.
* codebuddy — the session transcript (`~/.codebuddy/projects/…/<id>.jsonl`) is
  cut at the Nth-last human message on the active `parentUuid` branch.

Conversation only: file changes on the host are never reverted. Works in
BOTH execution modes (the journals are what `--resume` replays); a live
interactive TUI for the session is killed first and the next turn respawns
it resumed. A one-deep `*.rewind-bak` copy is left next to claude/codex
files as a safety net. Advertised as the per-harness `rewind` cap and as
`/rewind` in `slash_commands`.

### Whose sessions get listed

Human-started sessions only (subagents / empty shells filtered). `&all=1`
shows everything. Lookups by id never filter.

### Host→phone file drop

Default: **`~/Public`** on macOS, **`~/.agentremoted/drop`** elsewhere
(`"drop_dir"` in config).

`GET /api/drop/<file>` streams with a `Content-Length` and accepts one
`Range: bytes=N-` (or `N-M`); send the `ETag` from the first reply back as
`If-Range` so a file replaced on the host restarts from zero (`200`) instead
of splicing two versions. `X-Drop-Size` is always the whole entry's size.
No size cap unless `"max_drop_mb"` is set above 0.

Auth: `X-Auth-Token` / `Authorization: Bearer` / `?token=`.

## Tests

```bash
cd daemon
python3 tests/smoke_test.py
python3 tests/cursor_test.py
python3 tests/copilot_test.py
python3 tests/codebuddy_test.py
python3 tests/render_test.py
python3 tests/focus_test.py        # focus state machine (unit)
python3 tests/focus_api_test.py    # focus over HTTP, incl. enrolment rules
```
