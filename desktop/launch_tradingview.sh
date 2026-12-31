#!/bin/bash
set -euo pipefail

PORT="${TV_CDP_PORT:-9222}"
HOST="127.0.0.1"
TV_BIN="/Applications/TradingView.app/Contents/MacOS/TradingView"

if [[ ! -x "$TV_BIN" ]]; then
  echo "Error: TradingView binary not found at $TV_BIN" >&2
  exit 1
fi

if [[ "${1:-}" == "--restart" ]]; then
  if pgrep -x "TradingView" >/dev/null 2>&1; then
    echo "Quitting existing TradingView instance..."
    osascript -e 'tell application "TradingView" to quit' || true
    for _ in $(seq 1 16); do
      if ! pgrep -x "TradingView" >/dev/null 2>&1; then
        break
      fi
      sleep 0.5
    done
  fi
fi

if curl -sf "http://${HOST}:${PORT}/json/version" >/dev/null 2>&1; then
  echo "TradingView CDP is already reachable at http://${HOST}:${PORT}"
  curl -sf "http://${HOST}:${PORT}/json/version"
  echo
  exit 0
fi

echo "Launching TradingView with --remote-debugging-port=${PORT} --remote-debugging-address=${HOST} ..."
"$TV_BIN" --remote-debugging-port="${PORT}" --remote-debugging-address="${HOST}" >/dev/null 2>&1 &
disown

for _ in $(seq 1 30); do
  if curl -sf "http://${HOST}:${PORT}/json/version" >/dev/null 2>&1; then
    echo "Ready! TradingView CDP endpoint:"
    curl -sf "http://${HOST}:${PORT}/json/version"
    echo
    exit 0
  fi
  sleep 0.5
done

echo "Warning: TradingView launched, but http://${HOST}:${PORT}/json/version did not respond within 15s." >&2
echo "If TradingView was already running without the debug flag, re-run with: $0 --restart" >&2
exit 1
