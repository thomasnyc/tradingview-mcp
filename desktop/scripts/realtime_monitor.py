#!/usr/bin/env python3
"""Balanced near-real-time TradingView Desktop signal & risk monitor.

Balances low latency with low noise for the 3-strategy consensus suite:
  1. Polls every 5 minutes (--interval 300).
  2. Requires --confirm-scans 2 consecutive scans (~10 min) before confirming a flip.
  3. Applies a --cooldown-min 30 per-ticker cooldown to stop ping-pong chatter.
  4. Only sends macOS notifications on actionable flips (STRONG BUY / BUY / SELL / STRONG SELL)
     unless --notify-all is passed.

Read-only on your TradingView account (never modifies settings, profile, layouts,
watchlists, alerts, scripts, or chats). Stop anytime with Ctrl+C.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

DESKTOP_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = DESKTOP_ROOT.parent
sys.path.insert(0, str(DESKTOP_ROOT))

from tv_mcp.cdp_client import CDPClient  # noqa: E402
from tv_mcp.tradingview_tools import TradingViewTools  # noqa: E402


def is_actionable(advice: str) -> bool:
    up = advice.upper()
    return ("STRONG BUY" in up) or up.startswith("BUY ") or ("STRONG SELL" in up) or up.startswith("SELL ")


def notify_macos(title: str, message: str) -> None:
    try:
        subprocess.run(
            [
                "osascript",
                "-e",
                "on run argv",
                "-e",
                "display notification (item 1 of argv) with title (item 2 of argv)",
                "-e",
                "end run",
                "--",
                message,
                title,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except Exception:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Balanced 5-min TradingView Desktop signal monitor")
    parser.add_argument("--interval", type=int, default=300, help="Seconds between scans (default: 300 = 5 min)")
    parser.add_argument("--confirm-scans", type=int, default=2, help="Consecutive scans required to confirm a flip (default: 2)")
    parser.add_argument("--cooldown-min", type=int, default=30, help="Per-ticker alert cooldown in minutes (default: 30)")
    parser.add_argument("--notify-all", action="store_true", help="Notify on Hold/Risk shifts too, not just Buy/Sell")
    parser.add_argument("--watchlists", nargs="+", default=["Mag 7 Tech", "Tech"], help="Watchlists to scan")
    parser.add_argument("--once", action="store_true", help="Run a single scan and exit")
    args = parser.parse_args()

    cdp = CDPClient(timeout=60)
    tools = TradingViewTools(cdp_client=cdp)
    log_dir = REPO_ROOT / "reports" / "realtime"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "signals.jsonl"

    confirmed: dict[str, dict[str, Any]] = {}
    pending: dict[str, dict[str, Any]] = {}
    last_notified: dict[str, float] = {}

    print(
        f"Starting balanced monitor (interval={args.interval}s, "
        f"confirm={args.confirm_scans} scans, cooldown={args.cooldown_min}m, "
        f"watchlists={args.watchlists})..."
    )

    while True:
        now = datetime.now().astimezone()
        now_ts = time.time()
        ts = now.strftime("%Y-%m-%d %H:%M:%S %Z")
        try:
            if not cdp.reachable():
                print(f"[{ts}] TradingView CDP not reachable — retrying next cycle.")
            else:
                report = tools.tv_watchlist_report({"watchlists": args.watchlists})
                alerts: list[str] = []

                for s in report["stocks"]:
                    if "error" in s:
                        continue
                    sym = s["symbol"]
                    cur_advice = s["advice"]
                    cur_risk = s["risk_level"]
                    cur_key = (cur_advice, cur_risk)

                    prev = confirmed.get(sym)
                    if prev is None:
                        confirmed[sym] = {"advice": cur_advice, "risk": cur_risk, "price": s["price"]}
                        continue

                    if (prev["advice"], prev["risk"]) == cur_key:
                        pending.pop(sym, None)
                        continue

                    # Require consecutive confirmation scans to filter intrabar wick noise
                    pend = pending.get(sym)
                    if pend and pend["key"] == cur_key:
                        pend["count"] += 1
                    else:
                        pend = {"key": cur_key, "count": 1}
                        pending[sym] = pend

                    if pend["count"] < max(1, args.confirm_scans):
                        continue

                    # Flip confirmed — apply cooldown and actionable filter
                    pending.pop(sym, None)
                    advice_changed = prev["advice"] != cur_advice
                    important = args.notify_all or (advice_changed and (is_actionable(cur_advice) or is_actionable(prev["advice"])))
                    in_cooldown = (now_ts - last_notified.get(sym, 0.0)) < (args.cooldown_min * 60)

                    confirmed[sym] = {"advice": cur_advice, "risk": cur_risk, "price": s["price"]}
                    if important and not in_cooldown:
                        msg = f"{sym} ${s['price']}: {prev['advice']} -> {cur_advice} | Risk {prev['risk']} -> {cur_risk}"
                        alerts.append(msg)
                        last_notified[sym] = now_ts
                        print(f"[{ts}] CONFIRMED FLIP: {msg}")

                if alerts:
                    notify_macos("TradingView Confirmed Signal", f"{len(alerts)} flip(s): {alerts[0]}")
                else:
                    sm = report["summary"]
                    print(
                        f"[{ts}] Scan OK ({report['count']} tickers, {len(pending)} pending): "
                        f"{sm['strong_buy_or_buy']} Buy · {sm['hold']} Hold · "
                        f"{sm['sell_or_trim']} Trim/Sell · {sm['high_or_extreme_risk']} High/Extreme Risk"
                    )

                with log_file.open("a", encoding="utf-8") as fh:
                    fh.write(
                        json.dumps(
                            {
                                "timestamp": now.isoformat(),
                                "summary": report["summary"],
                                "confirmed_alerts": alerts,
                                "stocks": report["stocks"],
                            }
                        )
                        + "\n"
                    )
        except KeyboardInterrupt:
            print("\nStopped.")
            break
        except Exception as exc:
            print(f"[{ts}] Scan error: {exc}", file=sys.stderr)

        if args.once:
            break
        try:
            time.sleep(max(30, args.interval))
        except KeyboardInterrupt:
            print("\nStopped.")
            break


if __name__ == "__main__":
    main()
