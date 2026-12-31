# Linux support: an AT-SPI engine for the consent prompt

**Repo:** yes-dev
**Status:** Historical notes from @crimsonsunset's original engine in PR #20.
See [Linux setup](../linux.md) for the current optional tray and lock behavior.
**Effort:** ~half a day

## Overview

Upstream has Windows and macOS engines and no Linux. The target here is a
headless Ubuntu 26.04 box running XFCE over Chrome Remote Desktop, where an MCP
client on another machine drives the real, signed-in Chrome through
`chrome-devtools-mcp --autoConnect` over SSH. Every attach raises "Allow remote
debugging?", and with nobody watching the remote session each attach hangs
until it times out.

What was proven on Chrome 159 before writing the engine:

- The prompt is **not** its own X window. `xwininfo -root -tree` shows only the
  browser frame, so `xdotool search --name` can't find it. Clicking coordinates
  would work, but would move the pointer on a desktop someone may be using.
- AT-SPI is the Linux counterpart of macOS AX, and it exposes the prompt:

```
application  "Google Chrome"
  alert  "Allow remote debugging?"          <-- direct child of the app
    ... push button "Turn off in settings" | "Cancel" | "Allow"
  frame  "<tab> - Google Chrome"
    alert  "Allow remote debugging?"        <-- same alert, repeated under its frame
```

- Chrome only builds this tree when it is asked to at launch. Without
  `--force-renderer-accessibility=basic`, every frame reports 0 children. Setting
  `toolkit-accessibility`, `org.a11y.Status.ScreenReaderEnabled` and
  `ACCESSIBILITY_ENABLED=1` on a running or restarted Chrome did nothing. Only
  the flag worked.
- The AT-SPI `press` action on Allow completes the waiting CDP handshake, with
  no pointer movement and no focus change.

**This is not a port of the tray.** The box is headless, so there is nothing
for a tray icon to sit in. The engine runs alone, and the one safety net that
matters unattended (the burst guard) moves into it.

## Decisions

| Decision | Rationale |
|---|---|
| AT-SPI `press` action, not xdotool clicks or keystrokes | Same property the other two engines promise: no pointer, no focus stealing. xdotool would need coordinates (the prompt isn't a window) and would fight whoever is using the desktop |
| Launch Chrome with `--force-renderer-accessibility=basic` | The only thing that made Chrome publish its native-UI tree (see Overview). `basic` instead of full keeps web content out of the tree, so pages don't pay full a11y cost |
| Engine-only, no tray | A headless box has no tray to show. `watcher_linux.py` owns the burst guard itself: more than 60 approvals in 60 s pauses it for 60 s, the same default as the other builds. No arm timer: on a box that exists to be driven by agents, "on" is the steady state |
| Scan only the app's direct children for the alert | The alert shows up at depth 1 under the application. Never walking into frames keeps every sweep out of web content, the lesson from `shave-down-macos-scan.md` |
| Log `[ACTION]` only after the alert is verified gone | Matches the log contract in `watcher_mac.py`. A prototype that logged when `press` returned could not be trusted for a count. The engine waits for `STATE_DEFUNCT` |
| Logs under `$XDG_STATE_HOME/yes-dev/` (`~/.local/state/yes-dev/yes-dev.log`) | XDG location for state that persists. Same line format and 1 MB rollover as the other builds, so the log stays readable by the same tooling |
| Start the engine and Chrome from desktop autostart (`~/.config/autostart/*.desktop`) | The session already has the right `DISPLAY` and `DBUS_SESSION_BUS_ADDRESS`. Running from SSH gets a different D-Bus and sees an empty desktop. A systemd user unit would need an import-environment step to get the same values |
| A user-level `google-chrome.desktop` override that adds the flag | Covers Chrome started from the panel, the menu, or as the default browser. Editing `/usr/share/applications` would be undone by every Chrome update |

## Scope

**In:**
- `watcher_linux.py`: verified dismissal before logging, `--once`, a
  single-instance lock
- `requirements.txt` note (`python3-pyatspi` is apt-only, not pip)
- `docs/linux.md` setup guide plus a README platform section
- `tests/linux/live-consent.sh` live check

**Out:**
- Wayland: not tried, and Wayland AT-SPI routing differs
- A tray, puffs, the burst dialog, or Settings UI on Linux (see Decisions)
- The relay / held connection (`cdp_relay.py`) on Linux: it cuts the number of
  prompts, but this engine already answers them in under a second
- Localised Chrome: English-only, like the other builds' defaults

## Architecture

```
Desktop session (DISPLAY, session D-Bus)
 ├─ autostart: google-chrome --force-renderer-accessibility=basic
 │     └─ writes ~/.config/google-chrome/DevToolsActivePort
 └─ autostart: python3 watcher_linux.py
       └─ every 250ms: AT-SPI desktop → "Google Chrome" app → direct children
            alert "Allow remote debugging?" → push button "Allow" → press
            → wait for the alert to go → log [ACTION]

MCP client ──ssh stdio──▶ box: npx chrome-devtools-mcp --autoConnect
                               └─ reads DevToolsActivePort → prompt → engine approves
```

## Phasing

### Phase 1: Harden the engine - done

- After `press`, poll up to 2 s for the alert to report `STATE_DEFUNCT` (a ref
  that throws also counts as gone). Only then write `[ACTION]`. Probed live:
  a real dismissal goes DEFUNCT in 2-55 ms and leaves the app's children
- Queued prompts are separate alerts with their own AT-SPI paths, all present
  at once, so the sweep presses each in turn
- Wait out Chromium's 500 ms input protector (`ACTIVATION_GUARD_S = 0.6`, the
  same as macOS), measured from the sweep that first saw each alert. Without
  it, a press on a brand-new alert returned success, did nothing, and hit the
  2 s verify timeout
- Don't warn about a missing Allow button until the alert is older than 2 s.
  Chrome publishes the alert before its buttons
- `--once`, and an `fcntl.flock` single-instance lock in the state dir
- Live check kept as [`tests/linux/live-consent.sh`](../../tests/linux/live-consent.sh)

**Outcome (measured):** 3, 5 and 8 parallel attaches each passed with exactly
one `[ACTION]` per client and clients connected in ~0.8 s. Four repeat runs of
3 passed with no warnings. A second engine exits 1 on the lock.

Found along the way: if a client gives up (timeout) before its prompt is
answered, Chrome leaves the prompt up. The next engine start approves it,
which is harmless, but it does count as an approval.

### Phase 2: Docs - done

- [`docs/linux.md`](../linux.md): install, the Chrome flag, running and
  autostart, behavior, limits, a troubleshooting table, and the live check
- README: intro line, a "Start on Linux" section, and the docs index
- `requirements.txt` comment, CHANGELOG `Unreleased` entry with the measurements

### Phase 3: Provision a real box from the guide - done

Built the box's setup (apt packages, a yes-dev checkout, the Chrome launcher
override, autostart entries for Chrome and the engine, and the
`devtools.remote_debugging.user-enabled` pref in `Local State`) from
`docs/linux.md` alone.

**Outcome (measured):** after a full reboot with no hand steps, Chrome was
running with the flag, the engine was running from autostart, the debugging
port was listening, and 3 parallel attaches connected in 0.75-0.9 s with 3
`[ACTION]` lines. A remote `chrome-devtools-mcp` `list_pages` call returned the
box's real tabs, approved with nobody at the screen.

## Key files referenced

| File | Note |
|---|---|
| [`watcher_mac.py`](../../watcher_mac.py) | Log contract (`[ACTION]` only after verified dismissal), CLI shape |
| [`watcher.ps1`](../../watcher.ps1) | The other "press, don't click" engine |
| [`docs/planning/shave-down-macos-scan.md`](shave-down-macos-scan.md) | Why the scan must stay shallow |
| [`docs/architecture.md`](../architecture.md) | Process layout of the other two platforms |

## Related documentation

- [ChromeDevTools/chrome-devtools-mcp#825](https://github.com/ChromeDevTools/chrome-devtools-mcp/issues/825): persisted approval, closed as not planned
- [ChromeDevTools/chrome-devtools-mcp#1794](https://github.com/ChromeDevTools/chrome-devtools-mcp/issues/1794): stacked prompts with several clients
