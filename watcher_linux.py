"""Yes, Dev engine for Linux (X11): auto-approves Chrome's "Allow remote
debugging?" consent dialog through AT-SPI, the Linux accessibility bus.

Same idea as watcher_mac.py, with an optional tray: this targets headless boxes driven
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
    python3 watcher_linux.py --tray     # GTK 3 panel controls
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
LOCK_PATH = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".local/state") / "yes-dev/engine.lock"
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
    try:
        print(line, flush=True)
    except OSError:
        pass
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > 1_048_576:
            LOG_PATH.replace(LOG_PATH.with_name(LOG_PATH.name + ".1"))
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError as error:
        # A full volume must not stop the GLib timer or disable the burst guard.
        try:
            print(f"Cannot write {LOG_PATH}: {error}", file=sys.stderr)
        except OSError:
            pass


def find_consent_alerts(on_error) -> list:
    """Return every consent alert currently shown by a Chromium-family browser.

    @returns Pairs of (browser PID, object path) and alert accessible.
    """
    desktop = pyatspi.Registry.getDesktop(0)
    alerts = []
    for i in range(desktop.childCount):
        try:
            app = desktop.getChildAtIndex(i)
            if app is None or app.name not in BROWSER_APPS:
                continue
            pid = app.get_process_id()
            children = app.childCount
        except Exception as error:
            on_error(error)
            continue
        for j in range(children):
            try:
                host = app.getChildAtIndex(j)
                if host is None or host.getRole() != pyatspi.ROLE_ALERT:
                    continue
                if DIALOG_PATTERN.fullmatch(host.name or ""):
                    alerts.append(((pid, host.path), host))
            except Exception as error:
                on_error(error)
    return alerts


def find_approve_button(host):
    """Return the Allow button inside one consent alert, or None.

    @param host - The consent alert.
    @returns AT-SPI accessible for the button, or None.
    """
    return pyatspi.findDescendant(
        host, lambda n: n.getRole() == pyatspi.ROLE_PUSH_BUTTON and APPROVE_PATTERN.match(n.name or ""))


def press(host) -> bool:
    """Request an action. Only a subsequent defunct state confirms dismissal."""
    button = find_approve_button(host)
    if button is None:
        return False
    action = button.queryAction()
    for index in range(action.nActions):
        if action.getName(index) == "press":
            return bool(action.doAction(index))
    return False


def take_lock():
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    handle = LOCK_PATH.open("a+")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    handle.truncate(0)
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


class Engine:
    def __init__(self, observe, burst_limit):
        self.observe = observe
        self.burst_limit = burst_limit
        self.paused = False
        self.failed = False
        self.resume_at = 0.0
        self.count = 0
        self.recent = deque()
        self.pending = {}
        self.retry_at = {}
        self.confirmed = set()

    def verify(self):
        for key, (host, deadline) in list(self.pending.items()):
            try:
                gone = host.getState().contains(pyatspi.STATE_DEFUNCT)
            except Exception:
                # A bus timeout does not prove that the alert closed.
                gone = False
            now = time.monotonic()
            if gone:
                del self.pending[key]
                self.confirmed.add(key)
                self.count += 1
                self.recent.append(now)
                log("  APPROVED via AT-SPI press", "ACTION")
                if self.burst_limit and len(self.recent) > self.burst_limit:
                    self.resume_at = now + 60
                    self.recent.clear()
                    log("burst guard: pausing approvals for 60s", "WARN")
            elif now >= deadline:
                del self.pending[key]
                self.failed = True
                log(f"  dismissal unconfirmed for {key} after {VERIFY_WAIT_S}s", "WARN")

    def scan_error(self, error):
        if not self.failed:
            log(f"sweep error: {error}", "WARN")
        self.failed = True

    def tick(self, once=False):
        self.failed = False
        try:
            now = time.monotonic()
            while self.recent and now - self.recent[0] > 60:
                self.recent.popleft()
            self.verify()
            if self.paused or now < self.resume_at:
                return
            alerts = find_consent_alerts(self.scan_error)
            now = time.monotonic()
            keys = {key for key, host in alerts}
            self.confirmed.intersection_update(keys)
            self.retry_at = {k: v for k, v in self.retry_at.items() if k in keys}
            if self.observe:
                for key in keys:
                    if key not in self.retry_at:
                        log(f"dialog found at {key} (observe only)")
                        self.retry_at[key] = now + ACTIVATION_GUARD_S
                return
            for key in keys:
                self.retry_at.setdefault(key, now + ACTIVATION_GUARD_S)
            if once and alerts:
                time.sleep(ACTIVATION_GUARD_S)
            for key, host in alerts:
                if key in self.pending or key in self.confirmed or time.monotonic() < self.retry_at[key]:
                    continue
                # Reserve burst capacity for presses still awaiting confirmation.
                if self.burst_limit and len(self.recent) + len(self.pending) > self.burst_limit:
                    break
                try:
                    if press(host):
                        self.pending[key] = (host, time.monotonic() + VERIFY_WAIT_S)
                    else:
                        self.failed = True
                        log(f"  Allow press unavailable or refused for {key}", "WARN")
                except Exception as error:
                    self.failed = True
                    log(f"  action error for {key}: {error}", "WARN")
                self.retry_at[key] = time.monotonic() + VERIFY_WAIT_S
            while self.pending and once:
                self.verify()
                if self.pending:
                    time.sleep(0.05)
        except Exception as error:
            self.scan_error(error)


def main() -> int:
    ap = argparse.ArgumentParser(description="Yes, Dev Linux engine")
    ap.add_argument("--observe", action="store_true", help="log dialogs, never press")
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--once", action="store_true", help="one sweep, then exit")
    modes.add_argument("--tray", action="store_true", help="show the GTK 3 X11 tray menu")
    ap.add_argument("--interval-ms", type=int, default=250)
    ap.add_argument("--burst-limit", type=int, default=60, help="approvals per minute before pausing, 0 = off")
    args = ap.parse_args()
    if args.interval_ms <= 0 or args.burst_limit < 0:
        ap.error("interval must be positive and burst limit must be nonnegative")

    lock = take_lock()
    if lock is None:
        print(f"another engine holds {LOCK_PATH}, exiting", file=sys.stderr)
        return 1
    with lock:
        from gi.repository import Atspi
        Atspi.set_timeout(500, 1000)
        engine = Engine(args.observe, args.burst_limit)
        log(f"engine started pid={os.getpid()} observe={args.observe} once={args.once} burst={args.burst_limit}/min")
        if args.tray:
            from tray_linux import Gtk, Tray
            if not Gtk.init_check()[0]:
                print("Cannot open the X11 display for the tray", file=sys.stderr)
                return 1
            Tray(engine, args.interval_ms, LOG_PATH).run()
            return 0
        while True:
            engine.tick(args.once)
            if args.once:
                return int(engine.failed)
            time.sleep(2 if args.observe else args.interval_ms / 1000)


if __name__ == "__main__":
    raise SystemExit(main())
