#!/bin/sh
# Live check for watcher_linux.py against the real desktop Chrome.
# Run inside the X session (or with its DISPLAY and DBUS_SESSION_BUS_ADDRESS
# exported). Chrome must be running with --force-renderer-accessibility=basic and
# remote debugging on. Uses a throwaway state dir, never the real log.
#
#   sh tests/linux/live-consent.sh [clients]
#
# Passes when every client connects, the log has exactly one [ACTION] per
# client, and a second engine is refused by the lock.
set -eu
CLIENTS="${1:-3}"
case "$CLIENTS" in ''|*[!0-9]*|0*) echo "Use a positive client count" >&2; exit 2;; esac
ENGINE="$(cd "$(dirname "$0")/../.." && pwd)/watcher_linux.py"
PORT_FILE="$HOME/.config/google-chrome/DevToolsActivePort"
[ -f "$PORT_FILE" ] || { echo "FAIL: missing $PORT_FILE"; exit 1; }
state="$(mktemp -d)"
export XDG_STATE_HOME="$state"
engine_pid=""
cleanup() {
  if [ -n "$engine_pid" ]; then
    kill "$engine_pid" 2>/dev/null || true
    wait "$engine_pid" 2>/dev/null || true
  fi
  echo "Test records: $state"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
python3 "$ENGINE" --once --observe > "$state/scan.txt"
if grep -q 'dialog found' "$state/scan.txt"; then
  echo "FAIL: prompts already waiting"
  exit 1
fi

python3 "$ENGINE" > "$state/engine.txt" 2>&1 &
engine_pid=$!
sleep 1
kill -0 "$engine_pid"
if timeout 5 python3 "$ENGINE" --once 2>"$state/lock.txt" || ! grep -q 'another engine holds' "$state/lock.txt"; then
  echo "FAIL: second engine did not report a lock conflict"
  exit 1
fi

timeout 25 node - "$PORT_FILE" "$CLIENTS" <<'JS'
const fs = require('node:fs');
const [port, path] = fs.readFileSync(process.argv[2], 'utf8').trim().split(/\r?\n/);
const count = Number(process.argv[3]);
const deadline = setTimeout(() => {
  console.error('Missing Browser.getVersion response');
  process.exit(1);
}, 20000);
function check(id) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket('ws://127.0.0.1:' + port + path);
    ws.onopen = () => ws.send(JSON.stringify({id, method: 'Browser.getVersion'}));
    ws.onerror = () => reject(new Error('WebSocket failure'));
    ws.onclose = () => reject(new Error('Closed before version response'));
    ws.onmessage = event => {
      const reply = JSON.parse(event.data);
      if (reply.id !== id) return;
      if (reply.error || !reply.result?.product) return reject(new Error(event.data));
      console.log('Client', id, reply.result.product);
      resolve();
      ws.close();
    };
  });
}
Promise.all(Array.from({length: count}, (_, i) => check(i + 1)))
  .then(() => clearTimeout(deadline))
  .catch(error => { console.error(error); process.exit(1); });
JS

sleep 1
kill -0 "$engine_pid"
actions=$(grep -c '\[ACTION\]' "$state/yes-dev/yes-dev.log" || true)
[ "$actions" = "$CLIENTS" ] || { echo "FAIL: $actions approvals for $CLIENTS clients"; exit 1; }
echo "PASS: $CLIENTS clients, $actions approvals"
