# Linux setup (X11)

[Home](../README.md) | [Architecture](architecture.md) | [Troubleshooting](troubleshooting.md)

Linux has a standalone engine and an optional GTK 3 tray for X11.
[@crimsonsunset](https://github.com/crimsonsunset) contributed the original
[Linux engine, setup notes and live test](https://github.com/dev-newb/yes-dev/pull/20). `watcher_linux.py` finds the consent prompt
through AT-SPI, the Linux accessibility bus, and runs the AT-SPI `press` action
on **Allow**. It never moves the pointer or takes focus. It was built for a
headless box reached over Chrome Remote Desktop, where nobody is around to click.

The original engine was tested on Ubuntu 26.04, XFCE, Chrome 159, X11. Wayland has not been tried.

## Install

Python's AT-SPI bindings come from the distribution, not pip:

```bash
sudo apt install python3-pyatspi at-spi2-core
```

Use the system Python 3 interpreter. For the tray, also install
`sudo apt install python3-gi gir1.2-gtk-3.0`. Use a panel with an XEmbed
notification area, such as the XFCE Status Tray plugin with legacy icons enabled.

## Start Chrome so the prompt can be found

Chrome only publishes its own windows and dialogs to AT-SPI when asked to at
launch:

```bash
google-chrome --force-renderer-accessibility=basic
```

Without that flag, every Chrome window reports no children and the engine finds
nothing. Desktop accessibility settings (`toolkit-accessibility`, the
`org.a11y.Status` bus flags, `ACCESSIBILITY_ENABLED=1`) were not enough on
Chrome 159. `basic` exposes Chrome's own UI and keeps web pages out of the tree.

To make it stick, copy the system launcher into
`~/.local/share/applications/google-chrome.desktop` and add the flag to every
`Exec=` line. Do the same for any autostart entry that starts Chrome.

Then turn on **Remote Debugging** at `chrome://inspect/#remote-debugging`, the
same as on the other platforms. Each client attach raises the prompt.

## Run the engine

Start it inside the desktop session. It needs the session's `DISPLAY` and
`DBUS_SESSION_BUS_ADDRESS`. An SSH shell is usually on a different D-Bus and
sees an empty desktop.

```bash
python3 watcher_linux.py --tray     # approve prompts with an X11 tray menu
python3 watcher_linux.py            # approve prompts without a tray
python3 watcher_linux.py --observe  # log prompts, never press
python3 watcher_linux.py --once     # one sweep, then exit
```

Click the tray icon for the current mode and confirmed approval count.
**Pause approvals** suspends new presses. **Observe only** logs matching
dialogs without pressing Allow. Both controls apply to the current session.
**Open log** opens the log in the desktop's text viewer. **Quit** stops the
engine. Add `--tray` to the Exec line below for tray autostart.

To start it at login, add `~/.config/autostart/yes-dev.desktop`:

```ini
[Desktop Entry]
Type=Application
Name=Yes, Dev
Exec=python3 /path/to/yes-dev/watcher_linux.py
NoDisplay=true
```

All modes, including `--once`, share a lock at `$XDG_RUNTIME_DIR/yes-dev/engine.lock`
(fallback `~/.local/state/yes-dev/engine.lock`). Stop the running engine before
running a one-shot check. A failed scan or unconfirmed press returns a nonzero
status in one-shot mode.

## What it does

- Polls every 250 ms. It reads only the browser application's direct children,
  where each queued prompt appears as its own `alert`, so web content is never walked.
- Waits 0.6 s from first sight before pressing. Chromium ignores input in the
  first 500 ms after a security dialog appears, and a press in that window
  reports success while doing nothing.
- Writes `[ACTION] APPROVED via AT-SPI press` only after the alert reports
  `STATE_DEFUNCT`, so the count is real dismissals.
- Burst guard: more than 60 approvals in 60 s pauses approval for 60 s. Change
  it with `--burst-limit N`, or turn it off with `0`.

The log is `~/.local/state/yes-dev/yes-dev.log` (or under `$XDG_STATE_HOME`),
in the same line format as the other platforms, rolled at 1 MB.

## Not included

No disarm timer, puffs, or burst dialog: the target is a headless box
that agents use all day. No relay or held connection, and no Edge. English
dialog titles only.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `--once --observe` finds nothing while a prompt is on screen | Chrome was started without `--force-renderer-accessibility=basic`. Quit every Chrome process and start it again with the flag |
| The engine sees no applications at all | Wrong D-Bus. Run it from the desktop session, or export that session's `DISPLAY` and `DBUS_SESSION_BUS_ADDRESS` |
| `dismissal unconfirmed` warnings | Check for a slow or disconnected accessibility bus. The engine retries if the prompt is still present |
| An approval logged with no client waiting | A client gave up before its prompt was answered. Chrome keeps the prompt up, and the engine approves it later |

Run the live check (Node 22+) in a dedicated test session with the engine
stopped and Chrome started as above. It uses the session's Chrome profile and
a temporary log directory.

```bash
sh tests/linux/live-consent.sh 3
```

It opens N parallel CDP connections and passes only when every client connects,
there is exactly one `[ACTION]` per client, and a second engine is refused.
