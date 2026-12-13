"""Yes, Dev engine for Linux (X11): auto-approves Chrome's "Allow remote
debugging?" consent dialog through AT-SPI, the Linux accessibility bus.

Same idea as watcher_mac.py, minus the tray: this targets headless boxes driven
over Chrome Remote Desktop, so the burst guard lives in the engine itself.

Chrome only builds its native-UI accessibility tree when asked, so launch it
with `--force-renderer-accessibility=basic`. Without that every frame reports
zero children and nothing is ever found. The dialog then shows up as:

    application  "Google Chrome"
      alert  "Allow remote debugging?"        <-- one per queued prompt
        ... push button  "Turn off in settings" | "Cancel" | "Allow"
      frame  "<tab> - Google Chrome"
        alert  "Allow remote debugging?"      <-- same alert, repeated here

Only the application's direct children are read, so the frame copy and the web
content are never touched. Queued prompts (several clients at once) are all
present together, each with its own AT-SPI path.

AT-SPI's `press` action on Allow approves the socket (verified on Chrome 159:
the waiting CDP handshake completes). No pointer movement, no focus stealing.
`[ACTION]` is written only once the pressed alert reports STATE_DEFUNCT, which
Chrome sets within ~50ms of a real dismissal.

Needs the session's DISPLAY and DBUS_SESSION_BUS_ADDRESS, so run it from the
desktop session's autostart, not from SSH.

    python3 watcher_linux.py --observe    # log dialogs, never press
    python3 watcher_linux.py --once       # one sweep, then exit
    python3 watcher_linux.py              # the real loop
"""
from __future__ import annotations

import argparse
import fcntl
import os
import re
import sys
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import pyatspi

DIALOG_PATTERN = re.compile(r"^allow remote debugging\??$", re.I)
APPROVE_PATTERN = re.compile(r"^(allow|approve)$", re.I)
BROWSER_APPS = {"Google Chrome", "Chromium"}
DATA_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "yes-dev"
LOG_PATH = DATA_DIR / "yes-dev.log"
LOCK_PATH = DATA_DIR / "engine.lock"
VERIFY_WAIT_S = 2.0
# Chromium's InputEventActivationProtector drops input within 500ms of a
# security-sensitive dialog appearing, and an AT-SPI press is input. A press
# inside that window returns success and does nothing (seen on Chrome 159), so
# each alert waits this long from the sweep that first saw it. Same value as
# watcher_mac.py.
ACTIVATION_GUARD_S = 0.6


def log(message: str, level: str = "INFO") -> None:
    """Print and append one line in the format the trays parse, rolled at 1MB.

    @param message - Line body.
    @param level - Tag such as INFO, ACTION, WARN.
    """
    now = datetime.now()
    line = f"{now:%Y-%m-%d %H:%M:%S}.{now.microsecond // 1000:03d} [{level}] {message}"
    print(line, flush=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if LOG_PATH.exists() and LOG_PATH.stat().st_size > 1_048_576:
        LOG_PATH.replace(LOG_PATH.with_name(LOG_PATH.name + ".1"))
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def find_consent_alerts() -> list:
    """Return every consent alert currently shown by a Chromium-family browser.

    @returns AT-SPI accessibles for the alerts, oldest prompt first.
    """
    desktop = pyatspi.Registry.getDesktop(0)
    alerts = []
    for i in range(desktop.childCount):
        app = desktop.getChildAtIndex(i)
        if app is None or app.name not in BROWSER_APPS:
            continue
        for j in range(app.childCount):
            host = app.getChildAtIndex(j)
            if host is not None and host.getRole() == pyatspi.ROLE_ALERT and DIALOG_PATTERN.match(host.name or ""):
                alerts.append(host)
    return alerts


def find_approve_button(host):
    """Return the Allow button inside one consent alert, or None.

    @param host - The consent alert.
    @returns AT-SPI accessible for the button, or None.
    """
    return pyatspi.findDescendant(
        host, lambda n: n.getRole() == pyatspi.ROLE_PUSH_BUTTON and APPROVE_PATTERN.match(n.name or ""))


def is_gone(host) -> bool:
    """Whether an alert has been dismissed. A ref that can no longer be read counts as gone.

    @param host - The consent alert that was pressed.
    @returns True once Chrome has torn the alert down.
    """
    try:
        return host.getState().contains(pyatspi.STATE_DEFUNCT)
    except Exception:
        return True


def approve(host, age_s: float) -> bool:
    """Press Allow on one alert and wait for Chrome to dismiss it.

    Chrome publishes the alert before its buttons, so a missing button on a
    fresh alert is normal and only worth a warning once it has had time to fill in.

    @param host - The consent alert.
    @param age_s - Seconds since a sweep first saw this alert.
    @returns True only once the alert is verified gone.
    """
    button = find_approve_button(host)
    if button is None:
        if age_s > VERIFY_WAIT_S:
            log(f"  no button matched /{APPROVE_PATTERN.pattern}/ after {age_s:.1f}s - left alone", "WARN")
        return False
    action = button.queryAction()
    names = [action.getName(i) for i in range(action.nActions)]
    if "press" not in names:
        log(f"  Allow exposes no press action ({names})", "WARN")
        return False
    action.doAction(names.index("press"))
    deadline = time.monotonic() + VERIFY_WAIT_S
    while time.monotonic() < deadline:
        if is_gone(host):
            return True
        time.sleep(0.05)
    log(f"  alert {host.path} still up {VERIFY_WAIT_S}s after press, retrying next sweep", "WARN")
    return False


def take_lock():
    """Hold an exclusive lock for the life of the process so a second engine can't double-press.

    @returns The open lock file, or None when another engine holds it.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    handle = LOCK_PATH.open("w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def main() -> int:
    """Poll for consent alerts and approve them, pausing on a burst.

    @returns Process exit code.
    """
    ap = argparse.ArgumentParser(description="Yes, Dev Linux engine")
    ap.add_argument("--observe", action="store_true", help="log dialogs, never press")
    ap.add_argument("--once", action="store_true", help="one sweep, then exit")
    ap.add_argument("--interval-ms", type=int, default=250)
    ap.add_argument("--burst-limit", type=int, default=60, help="approvals per minute before pausing, 0 = off")
    args = ap.parse_args()

    lock = None if args.once else take_lock()
    if not args.once and lock is None:
        print(f"another engine holds {LOCK_PATH}, exiting", file=sys.stderr)
        return 1

    recent: deque[float] = deque()
    first_seen: dict[str, float] = {}
    log(f"engine started pid={os.getpid()} observe={args.observe} once={args.once} burst={args.burst_limit}/min")
    while True:
        try:
            alerts = find_consent_alerts()
            now = time.monotonic()
            first_seen = {host.path: first_seen.get(host.path, now) for host in alerts}
            for host in alerts:
                if args.observe:
                    log(f"dialog found at {host.path} (observe only)")
                    continue
                guard_left = ACTIVATION_GUARD_S - (time.monotonic() - first_seen[host.path])
                if guard_left > 0:
                    time.sleep(guard_left)
                if not approve(host, time.monotonic() - first_seen[host.path]):
                    continue
                log("  APPROVED via AT-SPI press", "ACTION")
                now = time.monotonic()
                recent.append(now)
                while recent and now - recent[0] > 60:
                    recent.popleft()
                if args.burst_limit and len(recent) > args.burst_limit:
                    log(f"burst guard: {len(recent)} approvals in 60s, pausing 60s", "WARN")
                    recent.clear()
                    time.sleep(60)
                    break
        except Exception as err:  # AT-SPI refs die mid-read when a dialog closes
            log(f"sweep error: {err}", "WARN")
            time.sleep(1)
        if args.once:
            return 0
        time.sleep(2 if args.observe else args.interval_ms / 1000)


if __name__ == "__main__":
    raise SystemExit(main())
