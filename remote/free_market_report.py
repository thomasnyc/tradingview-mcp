#!/usr/bin/env python3
"""Remote / Cloud Buy/Sell & Risk Level scanner (no TradingView or laptop required).

Uses free Yahoo Finance data via yfinance + pandas to run the exact same
3-strategy consensus logic (-3 to +3) and Risk Level rubric as the Desktop suite.
Optionally posts the Markdown summary to a Discord webhook if DISCORD_WEBHOOK_URL is set.
"""

from __future__ import annotations

import json
import math
import os
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yfinance as yf

REPO_ROOT = Path(__file__).resolve().parent.parent
WATCHLISTS_PATH = Path(__file__).resolve().parent / "watchlists.json"


def load_tickers(selected: list[str] | None = None) -> tuple[list[str], list[str]]:
    raw = json.loads(WATCHLISTS_PATH.read_text(encoding="utf-8")).get("watchlists", {})
    names = selected if selected else list(raw.keys())
    seen: set[str] = set()
    tickers: list[str] = []
    for name in names:
        for sym in raw.get(name, []):
            clean = str(sym).split(":")[-1].strip().upper()
            if clean and clean not in seen:
                seen.add(clean)
                tickers.append(clean)
    return names, tickers


def calc_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, math.nan)
    return (100 - (100 / (1 + rs))).fillna(100.0)


def calc_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    prev_close = df["Close"].shift(1)
    tr = pd.concat(
        [
            df["High"] - df["Low"],
            (df["High"] - prev_close).abs(),
            (df["Low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


def calc_supertrend(df: pd.DataFrame, factor: float = 3.0, period: int = 10) -> tuple[pd.Series, pd.Series]:
    atr = calc_atr(df, period)
    hl2 = (df["High"] + df["Low"]) / 2.0
    n = len(df)
    st = [math.nan] * n
    direction = [1] * n

    prev_upper: float | None = None
    prev_lower: float | None = None
    prev_dir = 1

    closes = df["Close"].tolist()
    hl2_l = hl2.tolist()
    atr_l = atr.tolist()

    for i in range(n):
        if pd.isna(atr_l[i]):
            continue
        upper = hl2_l[i] + factor * atr_l[i]
        lower = hl2_l[i] - factor * atr_l[i]
        if prev_lower is not None and prev_upper is not None:
            lower = lower if (lower > prev_lower or closes[i - 1] < prev_lower) else prev_lower
            upper = upper if (upper < prev_upper or closes[i - 1] > prev_upper) else prev_upper
        if prev_upper is None:
            d = 1
        elif prev_dir == 1 and closes[i] > upper:
            d = -1
        elif prev_dir == -1 and closes[i] < lower:
            d = 1
        else:
            d = prev_dir
        direction[i] = d
        st[i] = lower if d == -1 else upper
        prev_upper = upper
        prev_lower = lower
        prev_dir = d

    return pd.Series(st, index=df.index), pd.Series(direction, index=df.index)


def analyze_symbol(sym: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    try:
        df = yf.download(sym, period="18mo", interval="1d", progress=False, auto_adjust=False)
    except Exception as exc:
        return {"symbol": sym, "error": f"Download error: {exc}"}, None
    if df is None or df.empty:
        return {"symbol": sym, "error": "No data returned"}, None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    if len(df) < 55:
        return {"symbol": sym, "error": f"Insufficient bars ({len(df)})"}, None

    close = df["Close"]
    vol = df["Volume"].fillna(0)
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()
    rsi = calc_rsi(close, 14)
    atr = calc_atr(df, 14)
    st_val, st_dir = calc_supertrend(df, 3.0, 10)

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    macd_sig = macd.ewm(span=9, adjust=False).mean()
    macd_hist = macd - macd_sig

    basis = close.rolling(20).mean()
    dev = 2.0 * close.rolling(20).std(ddof=0)
    upper_bb = basis + dev
    lower_bb = basis - dev
    vol_avg20 = vol.rolling(20).mean()

    c = float(close.iloc[-1])
    prev_c = float(close.iloc[-2]) if len(close) > 1 else c
    chg_pct = ((c - prev_c) / prev_c) * 100.0 if prev_c else 0.0
    e50 = float(ema50.iloc[-1])
    e200 = float(ema200.iloc[-1])
    r = float(rsi.iloc[-1])
    r_low5 = float(rsi.iloc[-5:].min())
    a = float(atr.iloc[-1])
    sd = int(st_dir.iloc[-1])
    mh = float(macd_hist.iloc[-1])
    b = float(basis.iloc[-1])
    lb = float(lower_bb.iloc[-1])
    v_cur = float(vol.iloc[-1])
    v_avg = float(vol_avg20.iloc[-1]) if not pd.isna(vol_avg20.iloc[-1]) else 0.0
    low_cur = float(df["Low"].iloc[-1])
    support_20d = float(df["Low"].iloc[-20:].min())
    resist_20d = float(df["High"].iloc[-20:].max())

    # 3-Strategy Engines (matches desktop Triple Consensus Pine v6)
    s1 = 1 if (c > e200 and e50 > e200 and (r_low5 <= 45.0 or r > 50.0)) else (-1 if (c < e200 and r < 48.0) else 0)
    s2 = 1 if (c > e200 and sd < 0 and r > 50.0 and mh > 0) else (-1 if (sd > 0 and (c < e200 or (r < 48.0 and mh < 0))) else 0)
    s3 = 1 if (c > e200 and ((c > b and r > 52.0) or (low_cur <= lb and c > lb and r <= 42.0))) else (-1 if (c < b and r < 46.0 and (c < e200 or c < lb or v_cur > v_avg)) else 0)
    score = s1 + s2 + s3

    advice = "HOLD / WAIT"
    if score == 3:
        advice = "HOLD (OVERBOUGHT 3/3)" if r >= 75 else "STRONG BUY (3/3)"
    elif score == 2:
        advice = "HOLD (EXTENDED 2/3)" if r >= 75 else "BUY (2/3)"
    elif score == 1:
        advice = "HOLD / BUY DIPS (1/3)"
    elif score == -1:
        advice = "CAUTION / TRIM (-1/3)"
    elif score == -2:
        advice = "SELL (-2/3)"
    elif score == -3:
        advice = "STRONG SELL (-3/3)"

    atr_pct = (a / c) * 100.0 if c else 0.0
    dist_e200 = ((c - e200) / e200) * 100.0 if e200 else 0.0
    risk_pts = 0
    reasons: list[str] = []
    if atr_pct >= 4.5:
        risk_pts += 3
        reasons.append(f"high daily ATR {atr_pct:.1f}%")
    elif atr_pct >= 3.0:
        risk_pts += 2
        reasons.append(f"elevated ATR {atr_pct:.1f}%")
    elif atr_pct >= 2.0:
        risk_pts += 1

    if c < e200:
        risk_pts += 2
        reasons.append("below 200D EMA")
    elif dist_e200 > 25:
        risk_pts += 1
        reasons.append(f"+{dist_e200:.0f}% extended vs 200D EMA")

    if r >= 75:
        risk_pts += 1
        reasons.append(f"overbought RSI {r:.1f}")
    elif r <= 28:
        risk_pts += 1
        reasons.append(f"oversold RSI {r:.1f}")

    risk_level = "LOW"
    if risk_pts >= 5:
        risk_level = "EXTREME"
    elif risk_pts == 4:
        risk_level = "HIGH"
    elif risk_pts >= 2:
        risk_level = "MODERATE"

    return {
        "symbol": sym,
        "price": round(c, 2),
        "change_pct": round(chg_pct, 2),
        "advice": advice,
        "score": score,
        "engines": {
            "ema_pullback": "BULL" if s1 == 1 else ("BEAR" if s1 == -1 else "WAIT"),
            "supertrend_macd": "BULL" if s2 == 1 else ("BEAR" if s2 == -1 else "WAIT"),
            "bb_rsi": "BULL" if s3 == 1 else ("BEAR" if s3 == -1 else "WAIT"),
        },
        "risk_level": risk_level,
        "risk_reasons": reasons,
        "rsi_14": round(r, 1),
        "atr_pct": round(atr_pct, 2),
        "dist_ema200_pct": round(dist_e200, 1),
        "suggested_atr_stop": round(c - 2.5 * a, 2),
        "support_20d": round(support_20d, 2),
        "resistance_20d": round(resist_20d, 2),
    }, {
        "df": df,
        "ema50": ema50,
        "ema200": ema200,
        "upper_bb": upper_bb,
        "lower_bb": lower_bb,
        "st_val": st_val,
        "st_dir": st_dir,
        "rsi": rsi,
    }


def build_markdown(names: list[str], stocks: list[dict[str, Any]], now: datetime) -> str:
    valid = [s for s in stocks if "error" not in s]
    buys = sum(1 for s in valid if s.get("score", 0) >= 2 and "BUY" in str(s.get("advice", "")))
    sells = sum(1 for s in valid if s.get("score", 0) <= -1)
    holds = len(valid) - buys - sells
    high_risk = sum(1 for s in valid if s.get("risk_level") in ("HIGH", "EXTREME"))

    lines = [
        f"# Remote Tech Watchlist Report — {now.strftime('%Y-%m-%d %H:%M %Z')}",
        "",
        f"- **Source:** Yahoo Finance (`yfinance`, free / no TradingView required)",
        f"- **Watchlists:** {', '.join(names)} ({len(stocks)} unique tickers, `1D`)",
        f"- **Summary:** {buys} Buy/Strong Buy · {holds} Hold · {sells} Trim/Sell · {high_risk} High/Extreme Risk",
        "",
        "| Ticker | Price | Day % | Advice (Consensus) | Risk Level | ATR% | RSI(14) | vs EMA200 | Suggested Stop | 20D Support / Resist |",
        "| --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for s in stocks:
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
    for s in stocks:
        if "error" in s:
            continue
        eng = s["engines"]
        reasons = ", ".join(s["risk_reasons"]) or "normal volatility & trend regime"
        lines.append(
            f"- **`{s['symbol']}`** — **{s['advice']}** | "
            f"EMA=`{eng['ema_pullback']}`, ST+MACD=`{eng['supertrend_macd']}`, BB+RSI=`{eng['bb_rsi']}` | "
            f"Risk: **{s['risk_level']}** ({reasons})"
        )

    lines.extend(
        [
            "",
            "> **Risk Disclaimer:** Automated technical analysis only (not financial advice). Daily signals confirm at 4:00 PM ET bar close and do not protect against overnight/earnings gaps.",
            "",
        ]
    )
    return "\n".join(lines)


def post_discord(markdown: str) -> None:
    url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not url:
        return
    # Discord message limit is 2000 chars
    payload = json.dumps({"content": markdown[:1950]}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()


def main() -> None:
    from chart_renderer import render_ticker_chart

    selected = sys.argv[1:] or None
    names, tickers = load_tickers(selected)
    stocks: list[dict[str, Any]] = []
    charts_dir = REPO_ROOT / "reports" / "charts"

    for sym in tickers:
        info, series = analyze_symbol(sym)
        if series is not None:
            chart_file = render_ticker_chart(
                sym=sym,
                df=series["df"],
                ema50=series["ema50"],
                ema200=series["ema200"],
                upper_bb=series["upper_bb"],
                lower_bb=series["lower_bb"],
                st_val=series["st_val"],
                st_dir=series["st_dir"],
                rsi=series["rsi"],
                info=info,
                out_path=charts_dir / f"{sym}.png",
            )
            if chart_file is not None:
                info["chart_path"] = str(chart_file)
        stocks.append(info)

    now = datetime.now().astimezone()
    md = build_markdown(names, stocks, now)

    day_dir = REPO_ROOT / "reports" / now.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    dated = day_dir / f"{now.strftime('%H%M')}_remote_report.md"
    latest = REPO_ROOT / "reports" / "latest_remote_report.md"
    dated.write_text(md, encoding="utf-8")
    latest.write_text(md, encoding="utf-8")

    post_discord(md)
    print(md)


if __name__ == "__main__":
    main()
