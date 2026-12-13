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
set -u
CLIENTS="${1:-3}"
ENGINE="$(cd "$(dirname "$0")/../.." && pwd)/watcher_linux.py"
export XDG_STATE_HOME="$(mktemp -d)"
OUT="$XDG_STATE_HOME/clients.txt"
PORT_FILE="$HOME/.config/google-chrome/DevToolsActivePort"
fail() { echo "FAIL: $1"; kill "$ENGINE_PID" 2>/dev/null; exit 1; }

[ -f "$PORT_FILE" ] || { echo "FAIL: no $PORT_FILE, is remote debugging on?"; exit 1; }
[ "$(python3 "$ENGINE" --once --observe | grep -c 'dialog found')" = 0 ] || { echo "FAIL: prompts already waiting"; exit 1; }

python3 "$ENGINE" > "$XDG_STATE_HOME/engine.txt" 2>&1 &
ENGINE_PID=$!
sleep 1
python3 "$ENGINE" 2>/dev/null && fail "second engine was not refused"

for n in $(seq "$CLIENTS"); do
  timeout 20 node -e "
const p=require('fs').readFileSync('$PORT_FILE','utf8').split('\n');
const t=Date.now();const ws=new WebSocket('ws://127.0.0.1:'+p[0]+p[1]);
ws.onopen=()=>ws.send(JSON.stringify({id:1,method:'Browser.getVersion'}));
ws.onmessage=()=>{console.log('client$n ok',Date.now()-t,'ms');process.exit(0)}" >> "$OUT" 2>&1 &
done
wait_s=0
while [ "$(cat "$OUT" 2>/dev/null | grep -c ok)" -lt "$CLIENTS" ] && [ "$wait_s" -lt 20 ]; do sleep 1; wait_s=$((wait_s + 1)); done
sleep 1
kill "$ENGINE_PID"

cat "$OUT"
connected=$(grep -c ok "$OUT")
actions=$(grep -c '\[ACTION\]' "$XDG_STATE_HOME/yes-dev/yes-dev.log")
[ "$connected" = "$CLIENTS" ] || fail "$connected/$CLIENTS clients connected"
[ "$actions" = "$CLIENTS" ] || fail "$actions [ACTION] lines for $CLIENTS clients"
echo "PASS: $CLIENTS clients, $actions approvals"
