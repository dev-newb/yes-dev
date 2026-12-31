# Changelog

Newest first. Each entry says what changed and, where it matters, what was
measured - the numbers are from this repo's own runs, not estimates.

## Unreleased

### Linux: AT-SPI engine and optional X11 tray

[@crimsonsunset](https://github.com/crimsonsunset) contributed the Linux engine,
setup guide and live test in [PR #20](https://github.com/dev-newb/yes-dev/pull/20).
The optional `--tray` menu adds pause, observe, approval count, log access and quit.
The engine verifies pending presses together and keeps the lock in one-shot mode.
It writes `[ACTION]` only after the alert goes defunct,
waits out Chromium's 500 ms input guard,
holds a single-instance lock, and pauses for a minute past 60 approvals a
minute. Chrome must run with `--force-renderer-accessibility=basic`. Original engine results
on Chrome 159 (Ubuntu 26.04, XFCE): 3, 5 and 8 parallel clients each connected
in about 0.8 s, with exactly one approval logged per client. Setup is in
[docs/linux.md](docs/linux.md).

### macOS: a locked Mac no longer collects prompts nobody can approve

While the screen is locked, macOS hides the prompt from Accessibility, so each new
connection through the relay timed out after 20 seconds and left another prompt
behind. The relay now refuses it at once and says the Mac is locked; a connection
it already holds keeps working.
Thanks to [@JtMotoX](https://github.com/JtMotoX) for
[PR #28](https://github.com/dev-newb/yes-dev/pull/28).

### macOS: a locked screen is reported instead of looking idle

macOS still draws the consent windows on a locked screen and refuses
accessibility reads of other apps, so the engine saw nothing and the prompts
stacked. A locked screen now logs one ERROR naming how many consent-sized
windows are waiting, logs again only when that count changes, and resumes on
the first sweep after unlock. The process stays up.
Nothing can be approved until the Mac is unlocked. Thanks to
[@crimsonsunset](https://github.com/crimsonsunset) for
[PR #21](https://github.com/dev-newb/yes-dev/pull/21).

### macOS: Simplified Chinese prompts are approved

The engine only knew the English title and button, so Chrome and Edge running
in Simplified Chinese were left for a manual click. It now matches both of
their Chinese titles and the Chinese Allow button, as the Windows build does.
Thanks to [@luvletterldl](https://github.com/luvletterldl) for
[PR #23](https://github.com/dev-newb/yes-dev/pull/23).

### macOS: PyObjC 11 is no longer installed

PyObjC 11.0 and 11.1 keep a little memory on every Cocoa call, which adds up in
helpers that poll all day. Fresh installs on Python 3.9 used to get 11.1 and now
get 10.3.2. Newer Pythons already got a fixed release. If you run Python 3.9,
rerun `python3 -m pip install -r requirements.txt` and restart the app. Thanks
to [@50bbx](https://github.com/50bbx) for
[PR #22](https://github.com/dev-newb/yes-dev/pull/22).

### Windows: closed tabs no longer block a shared connection

Calls left open by closed tabs counted against a client's limit forever, which
could end in "Too many pending calls for this client" for every command. They are
now dropped when the tab closes, and calls stuck for over three minutes no longer
block new ones.
Thanks to [@JtMotoX](https://github.com/JtMotoX) for
[PR #26](https://github.com/dev-newb/yes-dev/pull/26).

## 1.6.3 - 2026-12-28

### Windows approval and status recovery

The supervisor recreates its temporary folder before starting a worker if
cleanup removed it. When many prompts arrive together, it gives the next free
slot to a browser process without a worker. New dialogs take priority over
repeated attempts for the same browser.

The status heartbeat keeps trying after a failed write, even if the error
log is also unavailable. This lets status updates resume when space is
available again.

### Windows: tray menu choices no longer prevent settings from saving

Picking a choice under **Stay on for**, **Approve notice**, or **Pause on burst**
stored the menu item itself instead of its value, because pystray passes the item
to any callback that takes two arguments. The choice had no effect or raised an
error, and no later setting could be saved until restart. 1.5.0 fixed the same
fault in the Speed menu only. The tests now pick every choice in all four menus.
Thanks to [@JtMotoX](https://github.com/JtMotoX) for
[PR #24](https://github.com/dev-newb/yes-dev/pull/24).

## 1.6.2 - 2026-10-29

The concurrent relay now drains buffered startup events without treating a
healthy client as a stalled reader. This fixes standard MCP connections to
profiles with many existing tabs. Queue byte/count limits and slow-client
timeouts remain in force. A 1,200-event regression test covers the failure.

### Windows: concurrent Chrome and Edge relay

Several CDP clients can now share one upstream browser connection. Chrome and
Edge have separate tray options, profiles, ports, logs, and helper processes.
Each client gets a browser-target session with its own discovery and auto-attach
state. Replies and session events are routed to their owner. Disconnect cleans
up that client's sessions and temporary contexts.

Browser-wide changes that can interfere with other clients are rejected.
Playwright connections need `noDefaults: true`. Shared tabs remain shared;
page edits are not undone. `Browser.close` disconnects only its caller.

Additional fault and load tests found and fixed a legacy download-command
bypass, retained IDs after context disposal, and cleanup after a timed-out
browser-session attachment. The load test also covers pipelined replies,
reconnects, stalled clients, nested workers, and cross-origin iframe sessions.

The isolated Windows run passed 171 regression tests. Native Chrome and Edge
each needed one approval for three concurrent clients. Four independent Chrome
DevTools MCP servers also passed together with one upstream per browser.
See the [setup and routing guide](docs/concurrent-relay.md) and
[test record](docs/testing/concurrent-relay.md). This is a Windows release;
macOS held-connection behavior is unchanged, with no new native macOS test run.

## 1.6.0 - 2026-10-19

### Windows: optional held Chrome connection

The tray can now own a local CDP relay that keeps one approved Chrome connection
open for sequential clients. Select **Options → Keep one Chrome connection open**
and point clients at `http://127.0.0.1:9333`. The option is off by default. A
concurrent client gets a separate connection and can need another approval.

The helper stops on Off, pause, Observe only, Quit, or tray process exit. It
records startup, exit, and connection errors and retries failed starts with a
delay. The approval engine remains separate. The portable build includes the
relay and websockets 15.0.1. Windows focus restoration and launch-time opening
are outside this change. See the [Windows relay guide](docs/windows-relay.md).

Adversarial tests hardened close-command decoding and connection cleanup. A
pending state-changing call or cancelled reset now retires the connection.
Status-file reads run separately from helper shutdown, unexpected wait errors
still trigger owned-process cleanup, and virtual-environment launches use a
direct child interpreter with the virtual environment's dependencies.

The final resource checks removed retention of unanswered read-only requests
after a client leaves, limited active unanswered calls to 4,096, and bounded
shutdown when a downstream client stops reading. Healthy manager checks now
avoid an extra lifecycle thread. A temporary status-file read failure no longer
applies the startup timeout to an already-ready helper. Retry delay returns to
its initial value after 60 seconds of healthy status.

## 1.5.0 - 2026-10-19

### Windows: ready-to-run portable ZIP

The release provides `YesDev-1.5.0-windows-x64.zip` with a native `YesDev.exe`
launcher, a private CPython 3.14.5 runtime, Tcl/Tk, pystray, Pillow, and six.
Extract the whole ZIP and run the launcher; no system Python or pip is needed.
The runtime uses an isolated module path. Existing settings stay under
`%LOCALAPPDATA%\YesDev`. The launcher is unsigned and requires Windows x64,
Windows PowerShell 5.1, .NET Framework 4.x, and the desktop Explorer shell.

The build script pins app dependency versions, includes license files, records
the source commit and per-file hashes, and writes a ZIP checksum. The extraction
test checks every file and runs the launcher with external Python paths blocked.
The separate private-browser test runner can validate an extracted runtime.

### Windows: independent startup and exit records

The Windows entry point now asks the desktop Explorer process to start the tray
when the caller is a tool or terminal. It verifies the child's desktop parent
and job limits. A single process-breakaway flag is not used as proof that all
outer jobs were left. Existing shortcuts use the same guarded entry point.

Per-session lifecycle records include process and parent identity, job limits,
startup readiness, heartbeats, exit requests, supervisor exits, exception
tracebacks, and actual process exit codes. A separate exit watcher can record
termination that bypasses Python cleanup. Native fault output is retained.
The next startup marks a missing exit record as unknown if both processes were
stopped. The tray has an **Open startup/exit records** item.

No-UI process tests close a test caller's kill-on-close job and require the
independent app to survive. Other tests cover import/main/thread exceptions,
forced termination, cleanup bypass, normal exits, and simulated session messages.
No user browser or OS shutdown is used for those tests.

### Windows: speed selection and stalled approval recovery

All three Speed menu choices now pass their integer interval to the watcher.
Previously, pystray's menu-item argument replaced that value, which prevented
config saves and made PowerShell exit repeatedly.

The tray now starts a Win32 supervisor with up to four dialog-scoped workers.
UI Automation calls, dismissal checks, and COM finalizers run in the workers.
A worker that stops reporting progress is terminated after five seconds and
its prompt is retried with the native legacy method first. A Windows job object
terminates workers if the supervisor exits. Concurrent approval logs use a shared
mutex, released before console output.

Isolated Chrome and Edge tests cover all three speeds, English and Chinese,
observe mode, a forced 30-second stall, and termination during a blocked call.
The stall test requires other prompts to complete before recovery and requires
the stalled prompt's connection to complete after retry. Tests use private
desktops and fresh profiles; no active user browser is used.

### Windows: check the current dialog owner

Resolve each consent dialog's owning process by PID instead of caching browser
PIDs for five seconds. A restarted Chrome or Edge can now pass the owner check
on the next sweep. Unknown or unreadable owners remain blocked, with one warning
while a mismatch persists. Credit to @Long-Trinh-Tien for the per-PID lookup in
[401eb63](https://github.com/Long-Trinh-Tien/yes-dev/commit/401eb63516bf28a165675ffe4ba14740b603e7e1).
The fork's comma-splitting fix was already included through @Icather's PR #3.

### macOS: fast focus no longer stalls or refuses back-to-back connections

1.4.0 broke fast focus for agents that connect in quick succession, and slowed
every fast-focus connection by two seconds. The early-focus helper answered the
first message on each control connection and never noticed the second, so the
relay waited out a two-second timeout on every connection; and an agent arriving
within six seconds of the previous one found the helper still holding that dead
connection and was refused. Codex's three-client run hit it as an intermittent
"Connection lost".

The cause was the 1.4.0 change that stopped the helper polling. Its sockets are
watched by CoreFoundation, and a watch armed while data is already waiting
drops its callback if anything else reads that data first, after which it never
fires again. The helper accepted a connection and read its first message in the
same pass, which did exactly that. Now each socket is read only by its own watch:
the listening socket's watch only accepts, a client's watch only reads. Against
the real helper, five back-to-back control connections went from every reply
timing out and every other connection refused to every reply in under 4 ms. Idle
CPU stays at zero. Four new run-loop tests cover a message waiting at accept and
a later one, back-to-back connections, a refused second connection, and a quiet
connection staying quiet.

### macOS: Chrome asks for the held connection when you open it

With **Keep one Chrome connection open** on, the one prompt per launch used to
come whenever the first agent connected, which could be while you were working
in another app. Now the relay opens the held connection as soon as you start
Chrome yourself: once Chrome is the active app with its window on top, and
there has been no keyboard or mouse input for two seconds, so the sheet does not
catch a keystroke and a Space does not press Cancel. Chrome is already in front
at that moment, so the prompt takes nothing from you, and later agents find the
connection open.

It only happens for a Chrome that started while Yes, Dev was running, so an
already-open Chrome is never prompted out of turn; only within a minute of the
launch; and only once per launch, so a prompt you cancel is not repeated. If
Chrome starts in the background or you are busy in it, nothing changes: the
first agent opens the connection, as in 1.4.0.

Which app is in front is read from Launch Services and the window server
together. NSWorkspace goes stale in a process without an AppKit event loop, and
the system-wide Accessibility query answered "cannot complete" on this Mac.

Fourteen new tests cover the launch decision, with stub probes and a fake
clock, and opening the held connection with no client against the strict fake
Chrome. Each rule, removed on its own, fails a test. Live on Chrome 154: a
foreground launch was approved once with no app switch and then served a raw
client and Playwright without another prompt; a background launch and a Chrome
already running were left alone until the first client; a restart was primed
again; seven seconds of real typing in the address bar held the prompt off
until 2.6 seconds after the last key, with nothing typed into the sheet; and a
cancelled launch prompt was not repeated.

## 1.4.0 - 2026-10-03

macOS: optionally keep one Chrome connection open, so Chrome asks once per
launch instead of once per client; helpers that can no longer outlive the tray;
a fast-focus helper that costs nothing while idle; and Chrome windows that stay
where you put them during an approval. Windows users have nothing new to
install.

### macOS: hold one Chrome connection, so Chrome asks once per launch

A new option under **SettingsÃ¢â‚¬Â¦ Ã¢â€ â€™ Focus & connection**, off by default:
**Keep one Chrome connection open**. With fast focus on, the relay keeps the
first approved Chrome connection open and lends it to one client at a time.
Later clients reuse it, so Chrome prompts once per launch instead of once per
client. A client that connects while another holds the connection gets its own
connection and its own prompt, as before. Fewer prompts is not the same as no
interruptions: a tool that opens a page in the foreground still brings Chrome
forward. In the live run, Playwright's new page did, for about a second, with
no prompt involved.

Taking turns on one connection needs care, because Chrome cannot tell the
clients apart. Every message id is renumbered on the way in and restored on
the way out, so a reply still in flight when a client leaves is dropped
rather than delivered to the next one, and so are events from that client's
sessions. When a client leaves, the relay switches off the browser-level
settings it changed (target discovery, auto-attach, download behavior,
request interception, certificate errors, permissions), then detaches its
sessions, before lending the connection again. Browser contexts are disposed
exactly when Chrome would dispose them on a disconnect, which is when they were
created with `disposeOnDetach: true`; measured on Chrome 154, contexts created
without it survive a direct disconnect, so they survive here too. Tabs it
opened stay open, as after a direct disconnect. If Chrome refuses a reset or
does not answer, the relay closes the held connection instead of lending it,
and the next client costs one prompt. While hold is on, `Browser.close` from
any client, held or not, ends that client only, never your Chrome.

Chrome shows its "controlled by automated test software" banner for as long
as the connection is held, observed live. That is the trade for the missing
prompts.

Run against real Chrome 154.0.8037.97 with real Playwright and Puppeteer, the
first version of this had two bugs. Chrome refuses to switch off browser-level
auto-attach unless `flatten` is set, so Playwright's auto-attach survived it
and the next client's new page hung waiting for a debugger. And a concurrent
client's own connection forwarded `Browser.close`, which closed Chrome under
the held client. Both are fixed. The fake Chrome the tests use now refuses
what real Chrome refused; the first version of the relay fails six of the new
tests, and every fix, undone on its own, is caught by the matching test.
Sequential reuse with one prompt, context disposal, Puppeteer, concurrent
fallback, Chrome restart, ten idle minutes and the banner all passed live.
After the fixes, a second live run passed all eight relay cases with no
refused or abandoned reset: the next client's pages load, a concurrent
client's `Browser.close` leaves Chrome running, and contexts survive or go
exactly as over a direct connection. A tab opened by hand after Playwright
left loaded and ran its script, so nothing was left waiting for a debugger.

### macOS: helpers stop with the tray even if it died while they were starting

Each helper the tray supervises exits when the tray goes, so that an engine
can never keep approving prompts with nothing watching the rate. Each one
learned its parent's pid by asking once it had started, though, and if the tray
died while a helper was still starting, the answer was already launchd and the
helper ran forever. That happened on this Mac: a faulty test left two engines
running unsupervised for about half an hour. They approved nothing. The tray
now passes its own pid, and every helper started by a parent that has already
gone exits on its first check. Live, the real tray was killed eleven times,
including five times in the instant after its helpers were created and before
the engine had finished starting; no helper outlived it by more than a second
in any trial.

### macOS: the fast-focus helper no longer polls

The early-focus helper checked its control socket on a 5 ms timer and woke
every 50 ms to notice signals, about 220 times a second for as long as fast
focus was on. It now sleeps until a socket, a signal or an app activation
needs it, and ticks quickly only while a connection request is armed, which
lasts at most two seconds. Idle for 15 seconds on this Mac, the helper went
from about 2% CPU to none measurable. It answered a control message in under
a millisecond and exited 25 ms after SIGTERM, removing its runtime files.
With the real tray idle for a minute it used 0.02 CPU seconds. Against real
prompts the early restore still landed, with Chrome in front for 39, 45 and
33 ms against 484, 436 and 431 ms for the normal guard, and input after ARM
still cancelled it.

### macOS: the sheet's window is no longer raised before Allow is pressed

The engine raised the consent sheet's Chrome window before every press, a
leftover from when the fallback was a pointer click. Neither the press nor
the keystroke needs it, and it reordered your Chrome windows: the one with
the sheet jumped above the one you were using. First proposed in
[#7](https://github.com/dev-newb/yes-dev/pull/7). A sheet that disappears
without a successful press is now logged as `AlreadyDismissed` rather than
credited to a raise. Three queued prompts were approved live with one press
each and no fallback. With the sheet on a Chrome window behind another, the
approval took one press, both windows kept their order and position, and
Chrome never came to the front.

## 1.3.0 - 2026-10-02

macOS: a native Settings window, fast focus through a local relay, and an engine
that no longer grows. Contains everything in 1.2.2 and 1.2.1. Windows users have
nothing new to install.

### macOS: settings window and optional fast-focus relay

**SettingsÃ¢â‚¬Â¦** opens a native window for approval, timing, notices, burst behavior,
login, diagnostics, and focus. Save validates values before applying them;
Cancel leaves saved settings alone. Writes use atomic replacement and preserve
unknown settings. The menu no longer asks macOS users to open a JSON file.

**Fast focus via local relay**, off by default, puts a short ARM/ACK handshake
immediately before each upstream Chrome connection. The relay preserves one
Chrome socket per client and serializes only connection establishment. It
supports browser URL discovery and browser WebSocket connections on loopback;
disconnects, timeouts, and input cancel pending focus requests. The tray stops
the relay while approvals are off, paused, or observing, and never runs the
normal focus guard alongside it.

The early-signal comparison against real Chrome 154 measured median focus
intervals of 434.5 ms normally and 72.5 ms with the early signal (four trials
each). All eight CDP connections succeeded, and no second Chrome activation was
observed after an early restore. This is a smaller interruption; it still
creates a prompt per connection and does not implement the persistent proxy.

Live relay validation on Chrome 154.0.8037.93 passed raw and Playwright
reconnects, two independent clients, one client disconnecting, Chrome restart
recovery, and input cancellation with a real CDP reply and zero focus restores.
All 47 automated tests and six native helper lifecycle checks passed; the
settings window also passed Save, Cancel, validation and reload checks.

Long-running watcher scans and puff notifications now drain temporary Cocoa
objects after each scan/frame. The watcher also avoids copied-string
accumulation in PyObjC's generic AX attribute output by reading each value
through an owned array, preserving Accessibility error handling.

The repaired build passed all 54 automated tests, native value/window lifetime
checks, and a 30-minute workload with 47 scenarios and 64 CDP connections.
Watcher idle footprint growth fell from 0.912 MiB/min to zero in the measured
interval; puff growth fell from 16.20 MiB to 0.44 MiB across the run. All test
processes cleaned up and saved settings were preserved. See `tests/README.md`
for the bounded scope, measurements and forced-restart counter caveat.

The normal guard now checks for input again after reading the consent sheet,
immediately before restoring focus. A deliberate click during a blocked sheet
lookup cancels that pending restore, including when the lookup lasts longer than
the quiet-input threshold. Regression, transport and settings tests plus native
UI/lifecycle checks are described in `tests/README.md`.

### macOS: quiet focus, an option that hands focus back when Chrome takes it

Chrome activates its own window the moment a client connects, before it has
built the consent sheet, and macOS lets it: the app asking for activation has
the last word, window flags do not veto it, and the only things that would are
a modified Chrome or a SIP-disabled Dock. So the prompt steals focus on every
connection, something Windows users never saw because Windows refuses
foreground changes from background processes.

`Settings > Focus & connection > Quiet focus`, off by default, runs a small helper
beside the engine (`focus_guard_mac.py`, its own process, alive only while the
engine is approving). It watches app activations and, when Chrome has just come
forward on its own with a consent sheet up, hands focus straight back to the app
that had it while the engine approves in the background. "On its own" means no
mouse or keyboard input in the previous half second; a click or a Cmd-Tab into
Chrome is left alone. The restore goes through Accessibility, asking the
previous app to activate itself, which macOS grants the way it granted Chrome.

Measured against a stand-in app that steals focus with the same two calls
Chrome's widget makes (`tests/mac/focus_flasher.py`), with WindowServer's own
frontmost log as the judge (`tests/mac/measure_quiet_focus.py`): over 31
flashes, including six 0.35 s apart, the stand-in was frontmost for a median of
13 ms and at worst 51 ms, and focus came back to the right app every time. The
sheet check in an already-settled browser was inexpensive; this stand-in test
did not measure the blocking lookup while a real consent sheet animates. The
real-prompt measurement above supersedes it for expected interruption length.

A blink, not prevention: keystrokes inside it reach Chrome's sheet, and a
full-screen app still changes desktops unless Mission Control's "switch to a
Space with open windows" setting is off. Removing the prompt itself means not
triggering it; `docs/planning/cdp-proxy.md` is the plan for that.

The config key is `quiet_focus`; the Windows build ignores it.

## 1.2.2 - 2026-09-30

### macOS

macOS on Chrome 153 and 154. The engine found the sheet, logged an approval, and
Chrome granted nothing. Two separate bugs, both invisible from the log as it was.

Thanks to [@crimsonsunset](https://github.com/crimsonsunset) for finding both,
proving the false approvals with a websocket held open across the approval rather
than trusting the sheet to vanish, and contributing the fix in
[#4](https://github.com/dev-newb/yes-dev/pull/4). That commit is preserved in the
history; the gates that follow came out of running it against Chrome 154.

#### macOS: the sheet is there, the title is not

Chrome 152 put "Allow remote debugging?" on the `AXSheet` itself. Chrome 153
leaves `AXTitle` and `AXDescription` empty and moves the string to an `AXHeading`
inside the sheet, so a title match found nothing while the prompt was on screen.
An untitled dialog whose heading matches now counts as the host. The heading walk
is capped at five levels and only runs for dialog-role children that are
themselves untitled, so the idle scan still costs what 1.2.0 measured.

#### macOS: AXPress is acknowledged and Allow never runs

`AXPress` returns `kAXErrorSuccess` on this button and the button does not fire -
Chrome's accessibility shim answers the action without dispatching it. Worse, the
re-press that 1.2.0 added to cover slow teardown *removes the sheet* on 153 while
leaving the debug socket unapproved. Both AX references go invalid, which is
exactly the signal used to mean "dismissed", so every one of those was logged
`APPROVED` with nothing granted. Verified by holding a CDP websocket open across
the approval: the log said approved, the socket never opened.

So the re-press is gone, and the fallback is a keystroke instead. `AXFocused` is
an attribute write rather than a command dispatch, and Chrome honours it, so
focus moves onto Allow; `Space` then goes to Chrome's pid via
`CGEventPostToPid`, which delivers keyboard events even though it silently drops
mouse events. Nine of nine approvals landed on Chrome 153.0.8010.48, each
verified by a websocket reaching `OPEN` rather than by the sheet vanishing, at
about 1.0 s from prompt to approval. The pointer does not move and the engine
never activates Chrome. `pyobjc-framework-Quartz` is required again, for
keyboard events only.

One promise the engine cannot keep on Chrome's behalf: Chrome activates its own
window when it shows this prompt. `DevToolsConnectionDialog` calls
`browser->GetWindow()->Activate()` before the sheet is built, unconditionally,
so the frontmost app becomes Chrome the moment a client connects, before the
engine has seen anything. WindowServer's own log confirms it on every run, on
the AXPress path and the keystroke path alike. The engine adds no activation
of its own; the approval, by either route, leaves the frontmost app as it found
it.

A sheet that survives both is logged `FAILED` and retried next sweep, as before.
There is still no synthetic mouse click anywhere in the engine.

#### macOS: a sheet is pressed only once it has stood for the activation guard

Chrome 154.0.8037.59, three clients queued, run hands-off: every `AXPress` made
within a poll of the sheet appearing returned success and did nothing, and every
press made a second later granted, each grant confirmed by the client's socket
reaching `OPEN` and answering `Browser.getVersion`. That is Chromium's
`InputEventActivationProtector`, which drops input for 500 ms after a
security-sensitive dialog appears, and on 154 it covers `AXPress`. The engine now
notes the sweep that first sees a sheet and presses it only once the guard has
passed, measured from then. A queued successor shares the predecessor's dedupe key
and is drawn the instant the predecessor goes, so the clock resets on each
verified approval. Cost: at most one poll plus the guard of latency on a fresh
sheet. `--once` therefore sees a sheet without pressing it; `--observe` is
unaffected.

On 154 the sheet is titled again (`AXTitle` "Allow remote debugging?", no heading
needed); the heading path stays for 153.

#### macOS: no keystroke without a live target, and no Tab walk without Keyboard navigation

Every keystroke is gated on the pressed sheet still being the same live node:
the references are re-read before the focus write, before each Tab and
immediately before Space, which must also still find Allow focused. An `AXPress`
that takes effect late would otherwise reach the keyboard path with the sheet
already gone, walk Tabs into whatever Chrome focuses next, and log a real
approval as `FAILED`, which the burst guard never counts. It is now reported as
the approval it was, with no key sent. A sheet that stops answering gets no key
either, and is retried next sweep.

The keyboard fallback depends on Keyboard navigation (System Settings > Keyboard,
bit 2 of `AppleKeyboardUIMode`), which is off by default. Chrome's dialogs follow
it. On 154 with it off, the `AXFocused` write on Allow read back false every time
and eighteen Tabs in eighteen attempts never reached the button; with it on, the
focus write landed and Space granted, four of four across three queued clients
and one with Chrome behind another app, each confirmed on the socket. With it off
the Tab walk is skipped and the sheet is retried next sweep. On 154 the fallback
is not reached at all once the press-age guard is in place.

#### macOS: the log says which decision was made

Every approval path now leaves a trail: each dialog-role candidate with its
label, heading and accept decision; the `AXPress` error code; and the liveness
and visibility of both references after each attempt. The false approvals above
were indistinguishable from real ones in the old log, which is why they survived
two releases.

## 1.2.1 - 2026-09-30

### Windows: browser matching, native fallback, and reliable counts

- Fix process-name parsing when **Include Microsoft Edge** is enabled. Chrome
  and Edge are now matched separately instead of as one comma-separated name.
- Support English and Simplified Chinese consent dialogs, including the distinct
  Chrome 154 and Edge Chinese titles.
- Replace the unavailable managed `LegacyIAccessiblePattern` type with the native
  COM interface. The fallback checks the original button identity, process and
  dialog before acting. It does not move the mouse or change focus.
- Count each completed dialog once across retries and queued prompts that reuse
  a window handle. Keep the confirmation pending until its log event is saved.
- Preserve complete counter events across partial reads, log replacement and
  concurrent reading. Use shared append access, bounded write retries and safe
  rotation. A console failure cannot duplicate a saved event.

### Validation

All **143 checks** passed. Four-way browser tests completed **32 connections**
across Chrome and Edge, English and zh-CN, using normal and forced-fallback modes.
Both 30-minute full-process memory runs passed their preset limits: **480
connections and 480 saved counter events**, with no failures or watcher restarts.

Sampled private-memory peaks were **83.86 MiB** for normal invocation and
**86.82 MiB** for the fallback. Active post-warm-up median growth was 2.81 MiB
and 3.24 MiB. These finite runs do not establish indefinite stability. See the
[validation report and raw samples](docs/testing/windows-validation-2026-09-30.md).

### Updating and scope

This is a source release. On Windows, exit the tray app, update the source and
requirements, and restart it. Existing settings stay in `%LOCALAPPDATA%\YesDev`.
The published v1.2.1 tag contains the Windows fixes only; its macOS code is
unchanged. The macOS changes from [#4](https://github.com/dev-newb/yes-dev/pull/4)
and [#6](https://github.com/dev-newb/yes-dev/pull/6) shipped in 1.2.2.

### Thanks

Thanks to [@Icather](https://github.com/Icather) (ChengLong Han) for identifying
these Windows issues, providing clear reproductions, and contributing the fixes in
[#2](https://github.com/dev-newb/yes-dev/pull/2) and
[#3](https://github.com/dev-newb/yes-dev/pull/3). This update builds on that work
with further fixes and testing. The original commits are preserved in its history.

## 1.2.0

The macOS engine, hardened against real load. Most of this began as a pull
request from [crimsonsunset](https://github.com/crimsonsunset) (#1). The rest
came out of testing it against queued prompts on a live Chrome 152.

### macOS: a scan that costs nothing when idle

The engine walked every Chrome window's accessibility tree twelve levels deep,
four times a second, whether or not a prompt existed. On a loaded page that walk
descends into the page's own AX-exposed DOM. Measured here at ~85 ms per sweep,
a third of a core spent finding nothing. The PR author saw 150-160 ms and CPU in
double digits over hours. The dialog only ever lives one level below a browser
window, as a sheet or a direct child, so that is all the scan reads now.

| idle scan, per Chrome process | |
|---|---|
| 1.1.0 | ~85 ms |
| 1.2.0 | 0.4 ms |

### macOS: an approval is counted only once the sheet is really gone

`[ACTION]` used to be written the moment `AXPress` returned success. It is now
written only after the sheet is verified gone, and "gone" is judged by the
identity of the AX references that were pressed, never by what sits at their
coordinates. That distinction matters. Chrome queues the consent prompt when
several clients connect at once and draws the next one at exactly the position
and size of the one just dismissed, so a geometry check reports "still up" for a
sheet that has gone, and a real approval gets logged FAILED. The burst guard
counts `[ACTION]` lines, so it went blind in precisely the burst it exists for.

Measured, three clients queued. Before: one client let in, zero `[ACTION]`, one
FAILED. After: three in, three `[ACTION]`, zero FAILED.

### macOS: no synthetic clicks, and the pointer never moves

Under that load `AXPress` can report success while the sheet outlives the verify
wait. That is slow teardown, not a button that ignores AX. A longer AX messaging
timeout and a re-press clears it. In the same three-client run one approval
landed first time and two on the retry, with no click of any kind.

The PR had covered that case with a hardware mouse click, which works but moves
the pointer, the one thing this engine promises never to do. A cursorless
alternative, `CGEventPostToPid` bound to the sheet's own window, was tried four
ways and Chrome ignored every one. So there is no synthetic click in the engine
at all now. A sheet that outlives the retries is logged FAILED and pressed again
next sweep, an unbounded AX retry at poll rate with a visible trail in the log,
the same observable failure mode as Windows rather than a blind click.
`pyobjc-framework-Quartz` is no longer required.

### Also

- Run from a bare script, the macOS tray no longer puts an icon in the Dock or
  an entry in Cmd-Tab. It declares itself an accessory, as a proper bundle would.
- `watcher_mac.py --diagnostics` logs trust, process discovery and per-sweep
  scan timing every five seconds. Cheap, and it is what produced the numbers
  above.

## 1.1.0

Two headline changes: **macOS support**, and a **critical memory fix for
Windows**. If you run the Windows build, this update is not optional.

### Windows: the engine leaked, and could outlive its tray

The 1.0.0 engine walked the UI Automation tree on every sweep - four times a
second - to look for a dialog that is almost never there. UI Automation elements
are COM objects behind managed wrappers, and their memory is native: it exerts
no pressure on the managed heap, so .NET never feels any need to collect, and
nothing is released. The classic huge-private-bytes, tiny-managed-heap shape.

Reproduced at **~9 MB/min - about 13 GB/day - with no dialogs occurring at all**,
so the leak was entirely in the idle path. Found in the field at **51.5 GB**
private, 20.4 GB working set, after ten days, with Windows compressing 11.8 GB
of memory to cope.

The fix came from re-testing an assumption. The dialog is nested inside the
browser frame *in the UI Automation tree*, which is what the original engine was
built around - but as a **Win32 window it is top-level**
(`class=Chrome_WidgetWin_1`, `title='Allow remote debugging?'`). So finding it
needs no COM at all. The sweep is now one `EnumWindows` pass filtered to that
class, and UI Automation is touched only once a dialog actually exists, to read
the buttons and press Allow.

Measured over the same 2.5 minutes:

| | start | end |
|---|---|---|
| 1.0.0 | 97.9 MB | 123.3 MB, still climbing |
| 1.1.0 | 80.2 MB | 81.1 MB, flat across six samples |

After two hours of live running: 81.9 MB, up 0.3 MB in the last hour. Handle
count is flat too, and approval latency is unchanged at 2.3s.

Belt and braces, since the remaining UI Automation use is not zero: a garbage
collection after any sweep that touched it, `$Error` cleared periodically
because an ErrorRecord retains whatever threw, and a 400 MB ceiling that exits
so the tray starts a clean engine rather than growing without bound.

**The orphan.** That 51.5 GB engine had been running for five days with no tray
behind it. Both mitigations - the burst guard and the disarm timer - live in the
tray, so an orphaned engine is not merely a leak: it is approving prompts with
nothing watching the rate. The engine now takes `-ParentPid` and exits when the
tray goes, matching `--exit-with-parent` on macOS. Verified: killing the tray
alone stops the engine within 1.5 seconds.

If you are updating from 1.0.0, `git pull` and restart the tray. Nothing in your
config changes.

### macOS support

The full port: an Accessibility-API engine, an `NSWindow` cloud overlay, a
status-bar tray, and a LaunchAgent for start-at-login. Verified on real hardware
(macOS 26, Chrome 152). The prompt is a browser-level feature, so it behaves the
same there.

The macOS build is newer and has far less mileage than the Windows one; the
README's Known limitations section says so plainly, including that the
Accessibility grant attaches to your Python binary until a signed `.app` bundle
exists.

### Also

- The Windows status icon is the app's own cloud with a white check, from the
  same seed as the macOS one, so both platforms wear one silhouette and only the
  colour changes with state. A plain circle read as an anonymous dot among the
  notification-area icons.
- One `requirements.txt` for both platforms, with markers.
- A logo, and documentation art generated from the app's own renderer.

## 1.0.0

First release.

Chrome 144+ asks for consent every time a client attaches to its remote
debugging endpoint. Drive Chrome with several agents and those prompts stack up,
each one blocking its client until a human clicks Allow. There is no flag or
policy to turn this off, and the request to persist approval was closed as not
planned, so the only route is to click it. `Yes, Dev` sits in the tray and
clicks it for you.

Four parallel attaches go from ~35 seconds of waiting on a human to 2.4-4.4
seconds, unattended.

### What's in it

- **Clicks the consent dialog** through UI Automation - no mouse movement, no
  focus stealing, works on background windows while you carry on typing.
- **Floating puff notices.** A toast card per approval is worse than the problem
  when approvals fire dozens of times an hour, so each one instead releases a
  small translucent cloud that drifts up from the tray and fades. Toast and
  silent modes are there if you prefer them.
- **Burst guard.** Reacts if approvals spike past 60/min (adjustable to
  30/120/off). By default it asks, with a five-second visible countdown: stop,
  or allow for one hour. Running the timer out stops it, since that is the safe
  answer to a burst you did not expect. It can also be set to stop silently and
  re-arm a minute later.
- **Auto-disarm timer.** Stay armed for 15 minutes, an hour, four hours, or
  until you turn it off - auto-approval is only a risk while it is on.
- **Start at login** via a Startup shortcut. No scheduled task, no admin rights.
- **Observe mode** logs the dialogs without clicking, for a first look.
- Optional Microsoft Edge support, adjustable poll rate, and an approval counter
  in the tray tooltip.

### Field data

From 8 days on the machine it was built on: 454 approvals, one failed click
(99.8%), no burst pauses at the default limit, and it restarted itself correctly
after a reboot. Twenty-one transient UI Automation errors were logged and
recovered from on the next 250ms sweep, costing nothing observable.

### Requirements

Windows, Chrome 144+, Python 3.9+ with `pystray` and `pillow`.

### Known limitations

English-language Chrome only (the dialog and button are matched by their text,
though both are overridable on `watcher.ps1`); the clouds are positioned for a
single unscaled display; Windows only by construction.
