#!/usr/bin/env python3
"""Standalone CLI generator for the Tech Watchlist Buy/Sell & Risk Markdown report."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tv_mcp.cdp_client import CDPClient  # noqa: E402
from tv_mcp.tradingview_tools import TradingViewTools  # noqa: E402


def main() -> None:
    watchlists = sys.argv[1:] if len(sys.argv) > 1 else ["Mag 7 Tech", "Tech"]
    cdp = CDPClient(timeout=60)
    tools = TradingViewTools(cdp_client=cdp)

    if not cdp.reachable():
        print("TradingView CDP not reachable — launching TradingView with loopback CDP...", file=sys.stderr)
        tools.tv_launch({"restart": True, "wait_seconds": 20})

    report = tools.tv_watchlist_report({"watchlists": watchlists})

    now = datetime.now().astimezone()
    day_dir = REPO_ROOT.parent / "reports" / now.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    dated_path = day_dir / f"{now.strftime('%H%M')}_tech_watchlist_report.md"
    latest_path = REPO_ROOT.parent / "reports" / "latest_report.md"

    s_sum = report["summary"]
    lines = [
        f"# Tech Watchlist Buy/Sell & Risk Report — {now.strftime('%Y-%m-%d %H:%M %Z')}",
        "",
        f"- **Watchlists Scanned:** {', '.join(report['watchlists'])} ({report['count']} unique tickers, `1D` timeframe)",
        (
            f"- **Summary:** {s_sum['strong_buy_or_buy']} Buy/Strong Buy · "
            f"{s_sum['hold']} Hold · {s_sum['sell_or_trim']} Trim/Sell · "
            f"{s_sum['high_or_extreme_risk']} High/Extreme Risk"
        ),
        "",
        "| Ticker | Price | Day % | Advice (Consensus) | Risk Level | ATR% | RSI(14) | vs EMA200 | Suggested Stop | 20D Support / Resist |",
        "| --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]

    for s in report["stocks"]:
        if "error" in s:
            lines.append(f"| `{s['symbol']}` | — | — | Error: {s['error']} | — | — | — | — | — | — |")
            continue
        lines.append(
            f"| `{s['symbol']}` | ${s['price']} | {s['change_pct']:+.2f}% | "
            f"**{s['advice']}** | **{s['risk_level']}** | {s['atr_pct']}% | "
            f"{s['rsi_14']} | {s['dist_ema200_pct']:+.1f}% | ${s['suggested_atr_stop']} | "
            f"${s['support_20d']} / ${s['resistance_20d']} |"
        )

    lines.extend(["", "## Engine Breakdown & Risk Notes", ""])
    for s in report["stocks"]:
        if "error" in s:
            continue
        eng = s.get("engines") or {}
        reasons = ", ".join(s.get("risk_reasons") or []) or "normal volatility & trend regime"
        lines.append(
            f"- **`{s['symbol']}`** — **{s['advice']}** | "
            f"Engines: EMA=`{eng.get('ema_pullback')}`, ST+MACD=`{eng.get('supertrend_macd')}`, BB+RSI=`{eng.get('bb_rsi')}` | "
            f"Risk: **{s['risk_level']}** ({reasons})"
        )

    lines.extend(
        [
            "",
            "> **Risk Disclaimer:** Automated technical analysis only (not financial advice). Daily signals confirm at bar close and do not protect against overnight/earnings gaps.",
            "",
        ]
    )

    md = "\n".join(lines)
    dated_path.write_text(md, encoding="utf-8")
    latest_path.write_text(md, encoding="utf-8")
    print(f"Saved report to {dated_path} and {latest_path}\n")
    print(md)


if __name__ == "__main__":
    main()
