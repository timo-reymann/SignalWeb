# Spike 001: wland as SignalWeb's display backend

**Question:** can [wland](https://github.com/pithings/wland) (a Wayland
compositor compiled to WebAssembly + a thin relay) replace the jlesage
`baseimage-gui` X11/noVNC stack as the way SignalWeb shows signal-desktop in
a browser tab?

**Why it might be better:** no VNC/self-signed HTTPS plumbing, plain-text
clipboard bridged with the page, changed-rect streaming instead of
always-pushing VNC, and `--profile session` keeps the app alive across page
reloads — the main gap of a browser-composited desktop.

**Why it might not:** signal-desktop is Electron; nobody has run it against
wland. Known wland limits that could hurt: keyboard layout fixed to US
(input maps `event.code` through a US evdev table — bad for a de_DE user),
no audio at all, no notification daemon, no xdg-desktop-portal (file
pickers), project is v0.1.x with one author.

## Sub-questions

| # | Question | How this spike answers it | Risk |
|---|----------|--------------------------|------|
| 1 | Does signal-desktop connect to wlandr and render? | build image, headless SDK lists windows + screenshots | High |
| 2 | Does it survive? (restart, page reload) | kill it, re-open page, check windows persist | Medium |
| 3 | Can you type into it? | headless `type()` probe + screenshot | Medium |
| 4 | German input (umlauts) via a real browser? | code inspection of `input.mjs` (browser test pending) | High |
| 5 | File picker (attachment upload) works? | click through to the attach dialog in a browser | Medium — not done yet |
| 6 | File drag & drop into the app? | custom page with an upload hook (`dnd.files`) | Solved by the page |
| 7 | Audio playback? | PulseAudio in the container streamed to WebAudio | Solved by the page |

## Setup

```sh
docker build -t signal-web-wland-spike -f spikes/001-wland/Dockerfile .
docker run --rm -p 127.0.0.1:8080:8080 signal-web-wland-spike
# page:    http://localhost:8080
# headless tests:
npm i wland@0.1.0-261205-78e4556
node spikes/001-wland/test-headless.mjs ws://127.0.0.1:8080/ws ./spike-shots
```

The page is [`index.html`](index.html), not wland's demo desktop: no
taskbar, the compositor fills the whole tab, and every toplevel is kept
maximized and can't be minimized (cage-style), so signal-desktop is the only
thing on screen and follows the tab's size. Alt+F9/F10/F11 and Alt+drag are
off.

wland version pinned: `0.1.0-261205-78e4556` (npm dist-tags latest at spike
time). signal-desktop `8.36.0`, same as the production Dockerfile pins.

> **Gotcha:** open the page at `http://127.0.0.1:8080`, not
> `http://localhost:8080`. The page derives the audio/upload service URL
> from the page's own hostname; browsers resolve `localhost` to `::1`
> first, and Docker's port proxy may only listen on IPv4 — so the page
> loads but the audio fetch fails while `curl` (which falls back to IPv4)
> says the port is open. `?audio=127.0.0.1:8081` overrides the host:port
> for mapped/proxied setups.

## The custom page (index.html)

The bundled demo page works, but a real SignalWeb build replaces it. This
spike ships a custom page closing the gaps found live:

- **File drag & drop into the app** — the client's dnd bridge already turns
  browser drops into Wayland drags, but without a `files` hook a file lands
  as raw content under its MIME type, which Chromium apps (Signal included)
  ignore. The page passes `dnd: { files }`: dropped files are uploaded to a
  small stdlib-only service in the container (`spike-services.py`, port
  8081) and offered to the app as `text/uri-list` pointing into
  `/var/spool/signal-drop` — the normal Electron drop path.
- **Audio playback** — wland has no audio at all (Wayland carries none).
  The container runs PulseAudio (null sink, what signal-desktop plays
  through); the service streams the sink monitor as s16le stereo 48 kHz
  chunked HTTP (`GET :8081/audio`), the page plays it via WebAudio
  (resume-on-first-interaction for the autoplay policy). This mirrors what
  jlesage's baseimage-gui does with `WEB_AUDIO=1`, minus the websocket
  framing. Mic capture stays a future item (absent in prod today too).
- **Notifications** — Signal puts unread counts in its window title; the
  page watches `view.windows()` and fires a browser Notification with the
  count when the tab is hidden.
- **Fullscreen** — `browserFullscreen: true` (an app's fullscreen
  fullscreens the browser tab) plus a toolbar button.
- **Kiosk** — every toplevel is kept maximized (cage-style), no taskbar,
  no window shortcuts: signal-desktop is the only thing on screen.

Verified in a real browser (Chromium): page connects, windows render,
audio RMS metered at exactly the expected amplitude for a test tone played
via `paplay` in the container, upload service round-trips, drag offer
delivered to the signal surface (`dragMotion` conn 1/surface 3, drop
delivered, file present in the container). Still needing a linked device:
attachment appearing in the chat UI, and a real OS drag (the automated
check used synthetic DragEvents, which can't carry `effectAllowed` the way
a real drag does).

## Findings

Tested on epsilon, 2026-12-06, `wlandr 0.1.0-261205-78e4556`, signal-desktop 8.36.0.
Screenshots in [`shots/`](shots/) (captured through the headless engine, i.e.
exactly the pixels a browser tab would draw).

**1. Rendering — WORKS.** signal-desktop attaches to wlandr as a plain
Wayland client (2 app conns) and renders completely: menu bar, QR link
screen, fonts, layout — no artifacts, no blank surfaces
([01-initial.png](shots/01-initial.png)). Only benign errors in its log
(no DRM render node — expected with `--disable-gpu`, no system bus socket).

**2. Session persistence — WORKS.** With `--profile session`, both windows
(signal + foot) survived a full engine disconnect/reconnect cycle — the
same thing a page reload or a closed-and-reopened tab does. A container
restart relaunches signal fresh; `/config` persistence is not ported in
this spike (jlesage volume wiring untouched).

**3. Input — WORKS (compositor path).** Headless-typed
`echo wland-typing-ok` into a terminal in the desktop; the command was
typed, executed and echoed ([03-foot-typed.png](shots/03-foot-typed.png)).
signal-desktop's own text field is NOT tested yet: the onboarding screen
has no text input, and exercising it needs a linked device.

**4. German input — BROKEN at the code level (blocker for de_DE).**
`wland`'s input maps `event.code` (physical key position) through a fixed
US evdev table and ignores `event.key` (the layout-aware value the browser
already computed). On a QWERTZ keyboard that produces:
`z`↔`y` swapped (German z sits at code `KeyY` → arrives as `y`), `ü`
(`BracketLeft`) arrives as `[`, `ß` arrives as `-`, ö/ä unreachable.
See `input.mjs` `sink.addEventListener("keydown")` → `EVDEV[ev.code]`.
Only mitigations today: type on a US layout, or paste; a real fix is an
upstream feature (layout/keymap option). Not yet double-checked in a live
browser, but the mechanism is unambiguous.

**5. File picker / attachment upload — NOT TESTED.** wland ships no
xdg-desktop-portal; whether Electron's GTK file chooser works as a Wayland
popup is untested. Needs a browser session + a linked device.

**Resources:** idle-ish container: 391 MiB RSS, ~0.4 % CPU. Spike image
1.08 GB. Build is one shot, no jlesage/Xvfb/x11vnc/noVNC plumbing anywhere.

## Verdict: CLOSED — staying on the noVNC stack (2026-12-06)

Live-tested with a linked device. Where it landed:

| Area | Result |
|---|---|
| Rendering, session persistence, plain-text clipboard, typing | ✅ **clipboard is wland's standout win** — it "just works" both ways |
| German keyboard layout | ❌ blocker, fix lives upstream (pithings/wland#5) |
| File drag & drop | ❌ the built-in bridge ignores OS file drops; the direct upload→uri-list path worked mechanically but Signal refused the drag (`drag action: 0`). Needs more protocol reverse-engineering than the spike warranted |
| Audio | ❌ distorts and stutters; raw PCM over chunked HTTP + a ScriptProcessor jitter buffer is not enough — this wants a real streaming transport and buffer design |
| Config volume | ⚠ mounting over `$HOME/.config` crashes Electron's `userData` resolution; prod image would need explicit `HOME`/`XDG_CONFIG_HOME` |

The architecture is sound and the clipboard alone is tempting, but with
layout, DnD and audio all open, the current jlesage/noVNC image is the
better daily driver. Revisit when wland lands: keyboard layout support,
a file-drop story for the selection bridge, and an audio answer — or when
someone builds those three on top. The branch is kept as reference.

### What worked
- signal-desktop runs as a native Wayland client under wlandr and renders
  pixel-perfect (question 1 — the big one)
- apps survive page reloads (`--profile session`), the main gap this
  replaces noVNC to solve (question 2)
- keyboard input reaches apps end-to-end (question 3, via a test target —
  signal's own field needs a linked device)

### What didn't
- German keyboard input (question 4): fixed US layout is a blocker for the
  de_DE use case as it stands
- file picker / attachments untested (question 5); audio and notifications
  are known-absent upstream and stay on the limitations list

### Surprises
- It worked on the first try: no special-casing of Electron beyond the
  chromium flags wland already documents (`--ozone-platform=wayland
  --no-sandbox --disable-gpu --disable-dev-shm-usage`) plus a session dbus
  via `dbus-run-session`
- The whole stack is ~1.3 MB of new binaries (wlandr + wasm page) replacing
  Xvfb + x11vnc + noVNC

### Recommendation for the real build
- The architecture is sound — proceed **only after** two browser-side
  checks with a linked device: (a) umlaut typing in a real browser (expect
  broken; then decide: US layout acceptable, or file an upstream
  layout-support issue first), (b) the attach/file-picker dialog.
- If both pass, the port is small: swap this spike's Dockerfile content
  into the production one, keep `/config` + the signal-desktop install
  logic, serve behind traefik/auth instead of self-signed 5800, and drop
  the noVNC clipboard/notification workarounds where wland covers them
  (plain-text clipboard yes; notifications need a custom page).
