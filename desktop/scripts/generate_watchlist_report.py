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


def check_event_risk(symbol: str) -> str:
    """Layer 2: Best-effort earnings proximity check (within 5 days). Falls back to CLEAR if yfinance is unavailable."""
    clean = symbol.split(":")[-1].strip().upper()
    try:
        import yfinance as yf  # type: ignore

        cal = yf.Ticker(clean).calendar
        if not cal or not isinstance(cal, dict):
            return "CLEAR"
        edates = cal.get("Earnings Date")
        if not edates:
            return "CLEAR"
        today = datetime.now().astimezone().date()
        for ed in edates:
            ed_date = ed.date() if hasattr(ed, "date") else ed
            days_away = (ed_date - today).days
            if 0 <= days_away <= 5:
                return f"EARNINGS SOON ({ed_date})"
    except Exception:
        pass
    return "CLEAR"


def main() -> None:
    watchlists = sys.argv[1:] if len(sys.argv) > 1 else ["Mag 7 Tech"]
    cdp = CDPClient(timeout=60)
    tools = TradingViewTools(cdp_client=cdp)

    if not cdp.reachable():
        print("TradingView CDP not reachable — launching TradingView with loopback CDP...", file=sys.stderr)
        tools.tv_launch({"restart": True, "wait_seconds": 20})

    report = tools.tv_watchlist_report({"watchlists": watchlists})
    for s in report.get("stocks", []):
        if "error" not in s:
            s["event_risk"] = check_event_risk(s["symbol"])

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
        "| Signal Time | Ticker | Price | Day % | Advice (Consensus) | Risk Level | ATR% | RSI(14) | vs EMA200 | Suggested Stop | 20D Support / Resist |",
        "| --- | --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]

    buy_stocks = [
        s
        for s in report["stocks"]
        if "error" not in s and isinstance(s.get("weighted_score"), (int, float)) and s["weighted_score"] >= 60 and "BUY" in str(s.get("advice", ""))
    ]
    buy_section = [
        "## Buy Signals — Take Profit & Prevent Loss Plan",
        "",
        "| Signal Time | Ticker | Entry Price | Advice | Take Profit 1 (1.5x ATR) | Take Profit 2 (3.0x ATR) | Prevent Loss / Stop (2.5x ATR) | R:R (to TP2) |",
        "| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    if buy_stocks:
        for s in buy_stocks:
            price = float(s["price"])
            atr_val = price * (float(s["atr_pct"]) / 100.0)
            stop_loss = float(s["suggested_atr_stop"])
            tp1 = round(price + 1.5 * atr_val, 2)
            tp2 = round(price + 3.0 * atr_val, 2)
            risk = max(price - stop_loss, 0.01)
            rr_tp2 = round((tp2 - price) / risk, 2)
            sig_time = s.get("signal_time") or now.strftime("%Y-%m-%d")
            buy_section.append(
                f"| `{sig_time}` | **`{s['symbol']}`** | ${price:.2f} | **{s['advice']}** | "
                f"${tp1:.2f} | ${tp2:.2f} | ${stop_loss:.2f} | 1 : {rr_tp2} |"
            )
    else:
        buy_section.append("| — | — | — | No active BUY/STRONG BUY signals | — | — | — | — |")

    if buy_stocks:
        buy_section.extend(["", "### Why These Buy Signals Triggered", ""])
        for s in buy_stocks:
            eng = s.get("engines") or {}
            bull_list = []
            if eng.get("ema_pullback") == "BULL":
                bull_list.append("EMA Pullback (`BULL`)")
            if eng.get("supertrend_macd") == "BULL":
                bull_list.append("Supertrend + MACD (`BULL`)")
            if eng.get("bb_rsi") == "BULL":
                bull_list.append("BB + RSI (`BULL`)")
            if eng.get("avwap_vol") == "BULL":
                bull_list.append(f"AVWAP `${s.get('avwap')}` + Vol `{s.get('vol_ratio')}x` (`BULL`)")
            if eng.get("rs_qqq") == "BULL":
                bull_list.append("RS vs QQQ (`BULL`)")
            if eng.get("squeeze_vcp") == "BULL":
                bull_list.append("Squeeze/VCP (`BULL`)")
            reasons_txt = ", ".join(bull_list) if bull_list else "consensus score met"
            buy_section.append(
                f"- **`{s['symbol']}`** (**{s['advice']}**, RSI `{s.get('rsi_14')}`, Trail Exit `${s.get('trail_exit')}`, Event Risk `{s.get('event_risk', 'CLEAR')}`): "
                f"{reasons_txt}; Risk **{s.get('risk_level')}**."
            )

    lines = lines[:-3] + ["", *buy_section, "", *lines[-3:]]

    for s in report["stocks"]:
        if "error" in s:
            lines.append(f"| — | `{s['symbol']}` | — | — | Error: {s['error']} | — | — | — | — | — | — |")
            continue
        sig_time = s.get("signal_time") or now.strftime("%Y-%m-%d")
        lines.append(
            f"| `{sig_time}` | `{s['symbol']}` | ${s['price']} | {s['change_pct']:+.2f}% | "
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
            f"Engines: EMA=`{eng.get('ema_pullback')}`, ST+MACD=`{eng.get('supertrend_macd')}`, BB+RSI=`{eng.get('bb_rsi')}`, AVWAP+Vol=`{eng.get('avwap_vol')}` | "
            f"AVWAP=`${s.get('avwap')}`, Vol=`{s.get('vol_ratio')}x` | "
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
