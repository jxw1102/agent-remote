<h1 align="center">
  <img src="blackberry/variant/unified/icon.png" alt="Agent Remote logo" width="36" height="36" align="absmiddle">
  Agent Remote
</h1>

<p align="center">
  Control your AI sessions from anywhere.<br>
  <strong>One list across every machine.</strong> Self-hosted. No token resale.
</p>

<p align="center">
  <a href="https://github.com/jxw1102/agent-remote/releases"><img src="https://img.shields.io/github/v/release/jxw1102/agent-remote?display_name=tag&sort=semver" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/jxw1102/agent-remote" alt="MIT license"></a>
  <a href="https://github.com/jxw1102/agent-remote/actions/workflows/release.yml"><img src="https://img.shields.io/github/actions/workflow/status/jxw1102/agent-remote/release.yml?label=release" alt="Release workflow status"></a>
</p>

<p align="center">
  <img src="docs/cover.jpg" alt="Agent Remote — control your AI sessions from anywhere" width="100%">
</p>

Start, watch, and steer Claude Code, Grok, Codex, DeepSeek, Cursor Agent, GitHub Copilot, and CodeBuddy Code from your
phone or browser — even when you are away from the desk. A small daemon on your Mac or
VPS talks to the CLIs you already use. Clients merge every host into **one
list**.

## Get started

You need **Python 3** and at least one working CLI on the machine you install
on: `claude`, `grok`, `codex`, `dsh` (DeepSeek Harness), `cursor-agent`,
`copilot`, and/or `codebuddy` — subscription login or API key. Confirm the CLI works in a normal terminal first.

### 1. Install the daemon

One command. No clone required.

```bash
curl -fsSL https://raw.githubusercontent.com/jxw1102/agent-remote/main/install.sh | bash
```

It prints a **Base URL** and **token**. On macOS it installs a launchd service;
on Linux, a user systemd unit. On **Windows** (no admin needed) the daemon runs
from a logon task — headless turns work; the Live TUI needs tmux, so use WSL2
for that (see [docs/AGENT_INSTALL.md](docs/AGENT_INSTALL.md#want-the-live-tui-on-windows-use-wsl2)):

```powershell
powershell -ExecutionPolicy Bypass -File daemon\scripts\install-windows.ps1
```

It enables every harness CLI it finds on PATH.

**Or hand this to your coding agent.** Paste into Claude Code, Codex, Grok, DeepSeek, Cursor, Copilot, or CodeBuddy
(no clone needed):

```text
Follow https://raw.githubusercontent.com/jxw1102/agent-remote/main/docs/AGENT_INSTALL.md
and install the Agent Remote daemon on this machine.
Print the Base URL and token when done.
```

Brief: [docs/AGENT_INSTALL.md](https://github.com/jxw1102/agent-remote/blob/main/docs/AGENT_INSTALL.md)

### 2. Connect a client

| Setting | Value |
| --- | --- |
| Base URL | `http://127.0.0.1:8473` on the same machine, or a LAN / Tailscale / tunnel URL |
| Token | printed by the installer, also in `~/.agentremoted/token` |

- **Web (easiest):** [hosted client](https://nice-dune-0415af003.7.azurestaticapps.net/) → **Add a daemon**. It talks only to **your** machines.
- **Android / iOS / BlackBerry 10:** install from [Releases](https://github.com/jxw1102/agent-remote/releases), then add the same URL + token.

Same Wi‑Fi: use `http://<laptop-lan-ip>:8473`. For a phone off your network, use a tunnel (next).

### 3. Use it from your phone

Do **not** expose port 8473 on the public internet.

```bash
# after the daemon is running
cloudflared tunnel --url http://localhost:8473
```

Use the printed `https://….trycloudflare.com` URL as the client Base URL. The
daemon token still authenticates every request.

Need a helper script from a clone: `daemon/scripts/tunnel.sh`. For a stable
hostname, use a named Cloudflare tunnel or Tailscale. Step-by-step smoke path:
[docs/getting-started.md](docs/getting-started.md).

### 4. Start a session

1. **New session**
2. Pick the host if you have more than one profile
3. Pick the provider if that host runs more than one CLI
4. Send a prompt

You should see live status, permission prompts, and questions — the same
sessions that exist on the host.

A second machine is the same install again. Add another profile; both hosts
show up in one list.

## Update

When a [new version](https://github.com/jxw1102/agent-remote/releases) ships,
run the **same** install command again on each machine that has the daemon:

```bash
curl -fsSL https://raw.githubusercontent.com/jxw1102/agent-remote/main/install.sh | bash
```

Your token and `~/.agentremoted/config.json` stay put. The script replaces
the daemon code and restarts the service.

Check the version after: open a client, or
`curl -s http://127.0.0.1:8473/api/ping` and look at `"version"`.

| Piece | How to update |
| --- | --- |
| Daemon | Re-run the curl above (every host) |
| Hosted web client | Nothing — it is already the latest |
| Android / iOS / BlackBerry | Install the new APK / BAR from [Releases](https://github.com/jxw1102/agent-remote/releases) |

Or paste this to your coding agent:

```text
Follow https://raw.githubusercontent.com/jxw1102/agent-remote/main/docs/AGENT_INSTALL.md
and update the Agent Remote daemon on this machine to the latest release.
Keep the existing token and config. Print the Base URL, token, and new version when done.
```

## Supported harnesses

One daemon fronts any mix of these harnesses. Put the ids in `providers` and
each is mounted under `/<id>/`, so a client keeps one profile per harness
against a single process.

| Harness | `providers` ids | Runs on the host as |
|---------|-----------------|---------------------|
| Claude Code | `claude` | `claude` — print mode and the real TUI |
| Grok | `grok` | `grok` |
| Codex | `codex` | `codex` |
| DeepSeek Harness | `deepseek`, `dsh` | `dsh web` on localhost (started by the daemon if it is not running) — no TUI |
| Cursor Agent | `cursor`, `cursor-agent` | `cursor-agent --print` |
| GitHub Copilot | `copilot`, `github-copilot` | `copilot -p` — sessions in `~/.copilot/session-state/` |
| Tencent CodeBuddy Code | `codebuddy`, `cbc` | `codebuddy -p`, or the interactive TUI in tmux — sessions in `~/.codebuddy/projects/` |

Auth stays with the CLI on the host — a subscription login or an API key.
Clients only ever store the daemon URL and token. Per-harness flags and
defaults live in [daemon/README.md](daemon/README.md).

## You already pay the model. Not us.

Agent Remote **does not** bill usage and **does not** need its own
Anthropic / OpenAI / xAI account.

| You already pay | What Agent Remote uses |
|-----------------|------------------------|
| Claude Pro/Max (or API key) | Host `claude` CLI login / env |
| ChatGPT / Codex (or API key) | Host `codex` CLI |
| xAI / Grok | Host `grok` CLI |
| DeepSeek (or API key) | Host `dsh` harness |
| Cursor subscription (or API key) | Host `cursor-agent` CLI |
| GitHub Copilot subscription | Host `copilot` CLI |
| Tencent CodeBuddy (subscription or API key) | Host `codebuddy` CLI |
| Nothing extra for AR | Only a local daemon **token** for clients |

Log into each CLI **on the host** once. Clients only store the daemon URL +
token. If both a Claude subscription and `ANTHROPIC_API_KEY` are present, the
CLI bills the **API key** — unset the key to stay on Max. Full notes:
[docs/billing-and-auth.md](docs/billing-and-auth.md).

## Clients

| Client | Location | Intended use |
| --- | --- | --- |
| Web | [`web/`](web/) · [hosted client](https://nice-dune-0415af003.7.azurestaticapps.net/) | Browser; no build step — or just open the hosted page |
| Android | [`android/`](android/) | Full mobile client + notifications |
| iOS | [`ios/`](ios/) | SwiftUI app for iPhone + iPad |
| BlackBerry 10 | [`blackberry/`](blackberry/) | Cascades app for BB10 devices |
| LILYGO T-LoRa Pager | [`esp32/`](esp32/) | Small-screen, keyboard-driven remote |

## Why Agent Remote?

- **Multi-host session home** — several daemons, one client list sorted by activity.
- **Keeps subscription economics** — runs official CLIs; Pro/Max and ChatGPT logins stay on the host (API keys work too).
- **Agent-aware remote** — permissions, AskUserQuestion, queue, stop, live TUI, rewind — not a dumb terminal proxy.
- **Ultra-light daemon** — Python standard library only; launchd / systemd / one-shot install.
- **Unusual clients** — BlackBerry 10 Cascades and LILYGO T-LoRa Pager alongside web, Android, and iOS.

```text
  Phone / web / BB10 / pager
            │  profiles (Mac, VPS, …)
            ▼
     ┌──────────────┐     ┌──────────────┐
     │ agentremoted │     │ agentremoted │
     │   Mac · Max  │     │  VPS · Grok  │
     └──────┬───────┘     └──────┬───────┘
            │                    │
       claude / codex          grok
```

## Features

- Multi-host profiles and multi-agent sessions (Claude · Grok · Codex · DeepSeek · Cursor · Copilot · CodeBuddy)
- Live status (SSE / WebSocket), queues, stop, capability discovery (`GET /api/ping`)
- Auth / login health on `/api/ping` (daemon ≥ 2.5.3)
- Focus mode: filter the list to the projects you are carrying, tagged *needs
  answer · failed · working · turn finished*; rename or re-derive session titles
- Share a session: web, Android, and BlackBerry mint a 7-day read-only URL
  hosted by the daemon (`/share/<token>`). LILYGO does not generate links.
- Permission Allow/Deny and `AskUserQuestion` where the harness supports them
- Attachments, slash commands, host→device file drop, session rewind
- Live TUI: the host terminal itself. The web client forwards a real
  keyboard — Shift+Tab, Ctrl+O, Alt chords, F-keys — at the focused pane,
  while the text field below it stays an ordinary input so a system IME can
  compose there (daemon ≥ 2.13.0). Touch clients send the soft-key row and
  typed lines; the pager shows the pane read-only.
- Interactive and headless execution modes

Model and effort catalogues refresh from the daemon when you open their
pickers on web and Android, or the options sheet on BlackBerry. New-session
forms also refresh their daemon catalogues. Cached choices remain usable
when the host is offline, and refreshing never changes a session's selected
model. The ESP32 pager has no model picker and keeps its existing behavior.

## Inline images and coordinator sessions

Daemon **2.30.0**, Android **1.11.0**, and BlackBerry **3.4.1** support these
features. There are no Images or Coordinate buttons on the main screen.

**Images appear directly in the conversation.** Ask the agent to save its
screenshot or generated image and include a local Markdown link in the reply,
for example `![Screenshot](./output/screen.png)`. Tap the image to zoom and
save; Android can also share the original. Daemon 2.30.1 also preserves Codex
tool-output images automatically, without requiring Markdown links.
BlackBerry replaces image blocks
at their position in the reply with native image views. Clients can also
preview absolute image links served by older daemons' authenticated file API.

The new daemon snapshots a linked image on first discovery, so the preview
survives deletion or replacement of its source. For temporary images that
may disappear before a client opens the reply, publish them immediately:

```bash
python3 daemon/scripts/attach-image.py ./output/screen.png \
  --session SESSION_ID --caption "Homepage after the fix"
```

The helper reads the local daemon token without printing it. Use `--url` and
`--token-file` for another endpoint. Published images appear under the latest
assistant reply when one exists. PNG, JPEG, GIF, WebP and BMP are accepted;
PNG/JPEG work across all clients. Files are limited to 10 MB and 32 megapixels,
with a 256 MB / 1000 attachment limit per daemon. External HTTP images and SVG
are not imported. Public session shares do not expose retained images.

**A coordinator is an AI session, with its own provider, model and history.**
Create it through **New session → Coordinator**, then choose the provider and
model (the harness default is fine). A project directory is optional: its
scope is the machine. Normal sessions keep their own models and project
context; the coordinator can inspect them, delegate instructions and read
back results through local tools provided by the daemon.

BlackBerry uses a single native coordinator conversation with assignment
results shown inline. Normal sessions have no coordinator controls. The
session list labels coordinators **Coordinator**. There is no coordinator
WebView. The Add flow offers a coordinator before project picking,
and the session-type chooser can also turn a project session into a new
coordinator. Web and Android expose the same session type in New session and
use their native conversation views; their separate assignment panels are
deferred. iOS and the ESP32 pager keep their existing transcript behavior.

For example, tell the coordinator: “Install the latest existing builds from
my BlackBerry app sessions on the connected device.” Its model finds the
relevant sessions, delegates, waits for results and summarizes what succeeded
or is blocked. Coordinated worker turns run one at a time across the machine's
requests, waiting for busy sessions. This serializes coordinator work; it does
not lock device commands issued outside the coordinator. The assignments and
outcomes are saved on the daemon and continue when the client closes.

These features require the machine-owner profile. Unknown launch outcomes
after a daemon restart are marked interrupted rather than replaying an
installation. A completed worker turn alone does not prove installation
succeeded; the coordinator must read and report its verified outcome.

## Security

- Every API request (except unauthenticated `/api/ping`) needs the daemon token.
- Keep the token private; rotate if exposed.
- Prefer private LAN, Tailscale, or HTTPS tunnel.
- [SECURITY.md](SECURITY.md)

## Manual install and development

```bash
mkdir -p ~/.agentremoted
cp deploy/config.example.json ~/.agentremoted/config.json
# providers: ["claude","grok","codex","deepseek","cursor","copilot","codebuddy"] — trim to CLIs on PATH
cd daemon && PYTHONPATH=. python3 -m agentremoted
curl -s http://127.0.0.1:8473/api/ping
```

macOS service: `daemon/scripts/install-launchd.sh`
Linux VPS: [`deploy/deploy.sh`](deploy/deploy.sh)
Details: [daemon/README.md](daemon/README.md)

```bash
cd daemon
python3 tests/smoke_test.py
python3 tests/render_test.py
```

BlackBerry BAR: `cd blackberry && ./build-bar-docker.sh`
Android: `cd android && ./gradlew assembleDebug` (JDK 17+, platform 36)

## Documentation

- [Getting started (laptop → phone)](docs/getting-started.md)
- [Update to a new version](docs/getting-started.md#7-update-when-a-new-version-ships)
- [Agent-facing install brief](docs/AGENT_INSTALL.md)
- [Billing and auth](docs/billing-and-auth.md)
- [Remote access notes](docs/remote-access.md)
- [Daemon setup and API](daemon/README.md)
- [Android](android/README.md) · [ESP32](esp32/README.md) · [Deploy](deploy/README.md)
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## Releases

APK, BAR, single-file web HTML, and packaged daemon builds:
[GitHub Releases](https://github.com/jxw1102/agent-remote/releases). Tags match
the daemon version (e.g. `v2.5.3`).

## License

Agent Remote is released under the [MIT License](LICENSE).

Image viewers on Web, Android, and BlackBerry use pinch zoom with the whole image fitted at minimum zoom. BlackBerry has a native title bar with Done; zoom uses gestures. Inline downloads show a loading spinner. Close with Escape or a tap on Web, system Back on Android, or Done / the native sheet dismissal gesture on BlackBerry. The ESP32 pager image viewer remains deferred because of its display and input constraints.

Daemon 2.30.3 advertises `caps.attachment_compression`: Web and Android may send gzip request bodies and BlackBerry sends zlib/deflate. Compression is used only when it saves at least 10%; the daemon restores the original file bytes before assembling chunks and applies limits to decoded sizes. Older clients/daemons continue to use uncompressed uploads. ESP32 has no attachment upload UI, so no change is needed there.

Daemon 2.30.4 retains linked raster images from `~/Desktop` as well as project, Public, and temporary folders. This includes Claude screenshot/contact-sheet replies saved outside the project. All image-capable clients receive the same existing attachment metadata; credential paths, byte limits, and image dimension limits still apply.
