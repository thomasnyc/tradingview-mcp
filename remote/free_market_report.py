#!/usr/bin/env python3
"""Remote / Cloud Intraday Buy/Sell Signal & Risk Report scanner.

Uses free Yahoo Finance data via yfinance + pandas to run the exact same
3-strategy consensus logic (-3 to +3) across INTRADAY bars (default 15m),
emitting exact ET timestamps (YYYY-MM-DD HH:MM ET) for every BUY / SELL signal
and plotting them directly on dark TradingView-style PNG candlestick charts.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

REPO_ROOT = Path(__file__).resolve().parent.parent
WATCHLISTS_PATH = Path(__file__).resolve().parent / "watchlists.json"
NY_TZ = ZoneInfo("America/New_York")

INTERVAL_PERIOD_MAP = {
    "5m": "10d",
    "15m": "1mo",
    "30m": "1mo",
    "1h": "3mo",
    "1d": "18mo",
}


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
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.where(~(avg_gain.notna() & (avg_loss == 0)), 100.0)
    return rsi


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


def format_bar_time(ts: Any, is_intraday: bool) -> str:
    if hasattr(ts, "tzinfo"):
        dt = ts.tz_convert(NY_TZ) if ts.tzinfo is not None else ts.tz_localize("UTC").tz_convert(NY_TZ)
        return dt.strftime("%Y-%m-%d %H:%M ET") if is_intraday else dt.strftime("%Y-%m-%d")
    return str(ts)


def calc_qqq_return_20(interval: str = "15m", period: str | None = None) -> float:
    """Fetch QQQ 20-bar return (%) for Relative Strength scoring."""
    use_period = period or INTERVAL_PERIOD_MAP.get(interval, "1mo")
    try:
        qdf = yf.download("QQQ", period=use_period, interval=interval, progress=False, auto_adjust=False)
        if qdf is None or qdf.empty or len(qdf) < 21:
            return 0.0
        if isinstance(qdf.columns, pd.MultiIndex):
            qdf.columns = qdf.columns.get_level_values(0)
        qc = qdf["Close"].dropna()
        if len(qc) < 21:
            return 0.0
        return float((qc.iloc[-1] - qc.iloc[-21]) / qc.iloc[-21] * 100.0)
    except Exception:
        return 0.0


def check_event_risk(sym: str) -> str:
    """Best-effort earnings proximity check (within 5 days)."""
    try:
        cal = yf.Ticker(sym).calendar
        if not cal:
            return "CLEAR"
        edates = cal.get("Earnings Date") if isinstance(cal, dict) else None
        if not edates:
            return "CLEAR"
        today = datetime.now(NY_TZ).date()
        for ed in edates:
            ed_date = ed.date() if hasattr(ed, "date") else ed
            days_away = (ed_date - today).days
            if 0 <= days_away <= 5:
                return f"EARNINGS SOON ({ed_date})"
    except Exception:
        pass
    return "CLEAR"


def analyze_symbol(
    sym: str,
    interval: str = "15m",
    period: str | None = None,
    min_consensus: int = 2,
    cooldown_bars: int = 6,
    qqq_ret20: float | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    use_period = period or INTERVAL_PERIOD_MAP.get(interval, "1mo")
    is_intraday = interval.lower() not in ("1d", "d", "1wk", "1mo")
    try:
        df = yf.download(sym, period=use_period, interval=interval, progress=False, auto_adjust=False)
    except Exception as exc:
        return {"symbol": sym, "error": f"Download error: {exc}"}, None
    if df is None or df.empty:
        return {"symbol": sym, "error": "No data returned"}, None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    df = df[~df.index.duplicated(keep="last")].sort_index()
    if len(df) < 55:
        return {"symbol": sym, "error": f"Insufficient bars ({len(df)})"}, None

    if hasattr(df.index, "tz") and df.index.tz is not None:
        df.index = df.index.tz_convert(NY_TZ)

    close = df["Close"]
    vol = df["Volume"].fillna(0) if "Volume" in df.columns else pd.Series(0.0, index=df.index)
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
    rsi_low5 = rsi.rolling(5).min()

    # Compute exact bar-by-bar 4-strategy consensus & state-latched BUY/SELL timestamps
    signals: list[dict[str, Any]] = []
    signal_state = 0
    last_buy_i = -999
    last_sell_i = -999
    scores: list[int] = []
    last_s = (0, 0, 0, 0)
    last_avwap = float(close.iloc[-1])
    last_vol_ratio = 1.0

    tp = (df["High"] + df["Low"] + df["Close"]) / 3.0
    tp_l = tp.tolist()
    low_l = df["Low"].tolist()
    vol_l = vol.tolist()

    for i in range(len(df)):
        ci = float(close.iloc[i])
        li = float(df["Low"].iloc[i])
        e50i = float(ema50.iloc[i])
        e200i = float(ema200.iloc[i])
        ri = float(rsi.iloc[i]) if not pd.isna(rsi.iloc[i]) else 50.0
        rl5i = float(rsi_low5.iloc[i]) if not pd.isna(rsi_low5.iloc[i]) else ri
        sdi = int(st_dir.iloc[i])
        mhi = float(macd_hist.iloc[i]) if not pd.isna(macd_hist.iloc[i]) else 0.0
        bi = float(basis.iloc[i]) if not pd.isna(basis.iloc[i]) else ci
        lbi = float(lower_bb.iloc[i]) if not pd.isna(lower_bb.iloc[i]) else ci
        vi = float(vol.iloc[i])
        vai = float(vol_avg20.iloc[i]) if not pd.isna(vol_avg20.iloc[i]) else 0.0

        # 4th engine: Anchored VWAP (20-bar swing low anchor) + Volume/Turnover (25%)
        win_start = max(0, i - 19)
        anchor_idx = min(range(win_start, i + 1), key=lambda k: low_l[k])
        pv_sum = sum(tp_l[k] * vol_l[k] for k in range(anchor_idx, i + 1))
        v_sum = sum(vol_l[k] for k in range(anchor_idx, i + 1))
        avwapi = (pv_sum / v_sum) if v_sum > 0 else ci
        vol_ratio = (vi / vai) if vai > 0 else 1.0
        last_avwap = avwapi
        last_vol_ratio = vol_ratio

        # 5th engine: Relative Strength vs QQQ (15%, evaluated on 20-bar return)
        q_ret = qqq_ret20 if qqq_ret20 is not None else 0.0
        sym_ret20 = ((ci - float(close.iloc[max(0, i - 20)])) / float(close.iloc[max(0, i - 20)])) * 100.0 if i >= 20 else 0.0
        rs_diff = sym_ret20 - q_ret

        # 6th engine: Squeeze / VCP Breakout (10%, BB vs Keltner 1.5x ATR)
        ai_cur = float(atr.iloc[i]) if not pd.isna(atr.iloc[i]) else 0.0
        ubb_i = float(upper_bb.iloc[i]) if not pd.isna(upper_bb.iloc[i]) else ci
        kc_u = bi + 1.5 * ai_cur
        kc_l = bi - 1.5 * ai_cur
        in_squeeze = (ubb_i <= kc_u and lbi >= kc_l)

        s1 = 1 if (ci > e200i and e50i > e200i and (rl5i <= 45.0 or ri > 50.0)) else (-1 if (ci < e200i and ri < 48.0) else 0)
        s2 = 1 if (ci > e200i and sdi < 0 and ri > 50.0 and mhi > 0) else (-1 if (sdi > 0 and (ci < e200i or (ri < 48.0 and mhi < 0))) else 0)
        s3 = 1 if (ci > e200i and ((ci > bi and ri > 52.0) or (li <= lbi and ci > lbi and ri <= 42.0))) else (-1 if (ci < bi and ri < 46.0 and (ci < e200i or ci < lbi or vi > vai)) else 0)
        s4 = 1 if (ci > avwapi and (ci > e200i or vol_ratio >= 1.0)) else (-1 if (ci < avwapi and vol_ratio >= 1.0) else 0)
        s5 = 1 if rs_diff >= 1.0 else (-1 if rs_diff <= -1.0 else 0)
        s6 = 1 if (in_squeeze and ci > bi and ci > e200i) else (-1 if (in_squeeze and ci < bi and ci < e200i) else 0)
        sc = s1 + s2 + s3 + s4 + s5 + s6
        wsc = s4 * 25 + s2 * 25 + s5 * 15 + s3 * 15 + s6 * 10 + s1 * 10
        scores.append(sc)
        last_s = (s1, s2, s3, s4, s5, s6)

        if i < 50:
            continue

        if wsc >= 60 and signal_state <= 0 and (i - last_buy_i >= cooldown_bars):
            signal_state = 1
            last_buy_i = i
            ai = float(atr.iloc[i]) if not pd.isna(atr.iloc[i]) else 0.0
            sig_stop = max(0.0, round(ci - 2.5 * ai, 2))
            sig_tp1 = round(ci + 1.5 * ai, 2)
            sig_tp2 = round(ci + 3.0 * ai, 2)
            sig_risk = max(ci - sig_stop, 0.01)
            sig_rr = round((sig_tp2 - ci) / sig_risk, 2)
            signals.append(
                {
                    "bar_idx": i,
                    "symbol": sym,
                    "type": "BUY",
                    "strength": "STRONG BUY" if wsc >= 80 else "BUY",
                    "score": sc,
                    "weighted_score": wsc,
                    "price": round(ci, 2),
                    "rsi": round(ri, 1),
                    "take_profit_1": sig_tp1,
                    "take_profit_2": sig_tp2,
                    "stop_loss": sig_stop,
                    "rr_tp2": sig_rr,
                    "time_str": format_bar_time(df.index[i], is_intraday),
                }
            )
        elif wsc <= -60 and signal_state >= 0 and (i - last_sell_i >= cooldown_bars):
            signal_state = -1
            last_sell_i = i
            signals.append(
                {
                    "bar_idx": i,
                    "symbol": sym,
                    "type": "SELL",
                    "strength": "STRONG SELL" if wsc <= -80 else "SELL",
                    "score": sc,
                    "weighted_score": wsc,
                    "price": round(ci, 2),
                    "rsi": round(ri, 1),
                    "time_str": format_bar_time(df.index[i], is_intraday),
                }
            )

    c = float(close.iloc[-1])
    prev_c = float(close.iloc[-2]) if len(close) > 1 else c
    chg_pct = ((c - prev_c) / prev_c) * 100.0 if prev_c else 0.0
    e200 = float(ema200.iloc[-1])
    r = float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else 50.0
    a = float(atr.iloc[-1]) if not pd.isna(atr.iloc[-1]) else 0.0
    support_20d = float(df["Low"].iloc[-20:].min())
    resist_20d = float(df["High"].iloc[-20:].max())
    score = scores[-1]
    s1, s2, s3, s4, s5, s6 = last_s
    weighted_score = s4 * 25 + s2 * 25 + s5 * 15 + s3 * 15 + s6 * 10 + s1 * 10
    event_risk = check_event_risk(sym)
    st_last = float(st_val.iloc[-1]) if not pd.isna(st_val.iloc[-1]) else 0.0
    trail_exit = round(max(st_last, last_avwap), 2) if max(st_last, last_avwap) < c else round(max(0.0, c - 2.0 * a), 2)

    advice = f"HOLD / WAIT ({weighted_score:+d}%)"
    if weighted_score >= 80:
        advice = f"HOLD (OVERBOUGHT {weighted_score:+d}%)" if r >= 75 else f"STRONG BUY ({weighted_score:+d}%)"
    elif weighted_score >= 60:
        advice = f"HOLD (EXTENDED {weighted_score:+d}%)" if r >= 75 else f"BUY ({weighted_score:+d}%)"
    elif weighted_score >= 20:
        advice = f"HOLD / BUY DIPS ({weighted_score:+d}%)"
    elif weighted_score <= -80:
        advice = f"STRONG SELL ({weighted_score:+d}%)"
    elif weighted_score <= -60:
        advice = f"SELL ({weighted_score:+d}%)"
    elif weighted_score <= -20:
        advice = f"CAUTION / TRIM ({weighted_score:+d}%)"

    atr_pct = (a / c) * 100.0 if c else 0.0
    dist_e200 = ((c - e200) / e200) * 100.0 if e200 else 0.0
    risk_pts = 0
    reasons: list[str] = []
    high_vol = 1.8 if is_intraday else 4.5
    elev_vol = 1.0 if is_intraday else 3.0
    if atr_pct >= high_vol:
        risk_pts += 3
        reasons.append(f"high {interval} ATR {atr_pct:.2f}%")
    elif atr_pct >= elev_vol:
        risk_pts += 2
        reasons.append(f"elevated {interval} ATR {atr_pct:.2f}%")
    elif atr_pct >= elev_vol * 0.6:
        risk_pts += 1

    if c < e200:
        risk_pts += 2
        reasons.append("below 200-bar EMA")
    elif dist_e200 > (10 if is_intraday else 25):
        risk_pts += 1
        reasons.append(f"+{dist_e200:.1f}% extended vs 200 EMA")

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

    last_sig = signals[-1] if signals else None
    last_sig_str = f"{last_sig['strength']} @ ${last_sig['price']} ({last_sig['time_str']})" if last_sig else "None"

    stop_loss = max(0.0, round(c - 2.5 * a, 2))
    tp1 = round(c + 1.5 * a, 2)
    tp2 = round(c + 3.0 * a, 2)
    risk_per_share = max(c - stop_loss, 0.01)
    rr_tp2 = round((tp2 - c) / risk_per_share, 2)

    return {
        "symbol": sym,
        "interval": interval,
        "price": round(c, 2),
        "change_pct": round(chg_pct, 2),
        "advice": advice,
        "score": score,
        "weighted_score": weighted_score,
        "last_signal": last_sig_str,
        "recent_signals": signals[-5:],
        "engines": {
            "ema_pullback": "BULL" if s1 == 1 else ("BEAR" if s1 == -1 else "WAIT"),
            "supertrend_macd": "BULL" if s2 == 1 else ("BEAR" if s2 == -1 else "WAIT"),
            "bb_rsi": "BULL" if s3 == 1 else ("BEAR" if s3 == -1 else "WAIT"),
            "avwap_vol": "BULL" if s4 == 1 else ("BEAR" if s4 == -1 else "WAIT"),
            "rs_qqq": "BULL" if s5 == 1 else ("BEAR" if s5 == -1 else "WAIT"),
            "squeeze_vcp": "BULL" if s6 == 1 else ("BEAR" if s6 == -1 else "WAIT"),
        },
        "avwap": round(last_avwap, 2),
        "vol_ratio": round(last_vol_ratio, 2),
        "rs_vs_qqq_pct": round(rs_diff, 2),
        "event_risk": event_risk,
        "trail_exit": trail_exit,
        "risk_level": risk_level,
        "risk_reasons": reasons,
        "rsi_14": round(r, 1),
        "atr_pct": round(atr_pct, 2),
        "dist_ema200_pct": round(dist_e200, 1),
        "suggested_atr_stop": stop_loss,
        "take_profit_1": tp1,
        "take_profit_2": tp2,
        "rr_tp2": rr_tp2,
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
        "signals": signals,
    }


def build_markdown(names: list[str], stocks: list[dict[str, Any]], now: datetime, interval: str) -> str:
    stocks = sorted(
        stocks,
        key=lambda s: (
            1 if "error" in s else 0,
            -(s.get("weighted_score") if isinstance(s.get("weighted_score"), (int, float)) else -999),
            -(s.get("rsi_14") if isinstance(s.get("rsi_14"), (int, float)) else 0),
        ),
    )
    valid = [s for s in stocks if "error" not in s]
    buys = sum(1 for s in valid if s.get("score", 0) >= 2 and "BUY" in str(s.get("advice", "")))
    sells = sum(1 for s in valid if s.get("score", 0) <= -1)
    holds = len(valid) - buys - sells
    high_risk = sum(1 for s in valid if s.get("risk_level") in ("HIGH", "EXTREME"))

    # Collect latest intraday BUY / SELL events across all stocks, newest first
    all_events: list[dict[str, Any]] = []
    for s in valid:
        for ev in s.get("recent_signals", [])[-2:]:
            all_events.append(ev)
    all_events.sort(key=lambda e: e["time_str"], reverse=True)

    lines = [
        f"# Remote Intraday Signal & Risk Report ({interval}) — {now.strftime('%Y-%m-%d %H:%M %Z')}",
        "",
        f"- **Source:** Yahoo Finance (`yfinance`, `{interval}` bars, exact ET timestamps)",
        f"- **Watchlists:** {', '.join(names)} ({len(stocks)} unique tickers)",
        f"- **Summary:** {buys} Buy/Strong Buy · {holds} Hold · {sells} Trim/Sell · {high_risk} High/Extreme Risk",
        "",
        "## Recent Buy / Sell Signals (Exact Time ET)",
        "",
        "| Time (ET) | Ticker | Signal | Price | Score | RSI(14) |",
        "| --- | --- | --- | ---: | ---: | ---: |",
    ]
    if all_events:
        for ev in all_events[:20]:
            lines.append(
                f"| `{ev['time_str']}` | **`{ev['symbol']}`** | **{ev['strength']}** | "
                f"${ev['price']} | {ev['score']:+d}/4 | {ev['rsi']} |"
            )
    else:
        lines.append("| — | — | No recent BUY/SELL flips | — | — | — |")

    # Collect all recent BUY signals with TP/SL across all stocks, newest first
    buy_events: list[dict[str, Any]] = []
    for s in valid:
        for ev in s.get("recent_signals", []):
            if ev.get("type") == "BUY":
                buy_events.append(ev)
    buy_events.sort(key=lambda e: e["time_str"], reverse=True)

    lines.extend(
        [
            "",
            "## Buy Signals — Take Profit & Prevent Loss Plan",
            "",
            "| Time (ET) | Ticker | Signal | Entry Price | Take Profit 1 (1.5x ATR) | Take Profit 2 (3.0x ATR) | Prevent Loss / Stop (2.5x ATR) | R:R (to TP2) |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    if buy_events:
        for ev in buy_events:
            lines.append(
                f"| `{ev['time_str']}` | **`{ev['symbol']}`** | **{ev['strength']}** | "
                f"${ev['price']} | ${ev['take_profit_1']} | ${ev['take_profit_2']} | "
                f"${ev['stop_loss']} | 1 : {ev['rr_tp2']} |"
            )
    else:
        lines.append("| — | — | No recent BUY signals | — | — | — | — | — |")

    lines.extend(
        [
            "",
            "## Profit-Taking & Exit Plan (Active BUY Signals)",
            "",
            "| Ticker | Entry Price | Advice | Take Profit 1 (1.5x ATR) | Take Profit 2 (3.0x ATR) | Exit / Stop (2.5x ATR) | R:R (to TP2) |",
            "| --- | ---: | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    buy_stocks = [s for s in valid if "BUY" in str(s.get("advice", "")) and s.get("score", 0) >= 2]
    if buy_stocks:
        for s in buy_stocks:
            lines.append(
                f"| **`{s['symbol']}`** | ${s['price']} | **{s['advice']}** | "
                f"${s['take_profit_1']} | ${s['take_profit_2']} | ${s['suggested_atr_stop']} | 1 : {s['rr_tp2']} |"
            )
    else:
        lines.append("| — | — | No active BUY/STRONG BUY setups | — | — | — | — |")

    if buy_stocks:
        lines.extend(["", "### Why These Buy Signals Triggered", ""])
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
                bull_list.append(f"RS vs QQQ `{s.get('rs_vs_qqq_pct'):+.1f}%` (`BULL`)")
            if eng.get("squeeze_vcp") == "BULL":
                bull_list.append("Squeeze/VCP (`BULL`)")
            reasons_txt = ", ".join(bull_list) if bull_list else "consensus score met"
            lines.append(
                f"- **`{s['symbol']}`** (**{s['advice']}**, RSI `{s.get('rsi_14')}`, Trail Exit `${s.get('trail_exit')}`, Event Risk `{s.get('event_risk', 'CLEAR')}`): "
                f"{reasons_txt}; Risk **{s.get('risk_level')}**."
            )

    lines.extend(
        [
            "",
            "## Full Watchlist Status & Risk Levels",
            "",
            "| Ticker | Price | Bar % | Current Advice | Risk | Last Exact Signal (ET) | TP1 / TP2 | Exit Stop |",
            "| --- | ---: | ---: | --- | --- | --- | --- | ---: |",
        ]
    )
    for s in stocks:
        if "error" in s:
            lines.append(f"| `{s['symbol']}` | — | — | Error: {s['error']} | — | — | — | — |")
            continue
        lines.append(
            f"| `{s['symbol']}` | ${s['price']} | {s['change_pct']:+.2f}% | "
            f"**{s['advice']}** | **{s['risk_level']}** | {s['last_signal']} | "
            f"${s['take_profit_1']} / ${s['take_profit_2']} | ${s['suggested_atr_stop']} |"
        )

    lines.extend(
        [
            "",
            "> **Risk Disclaimer:** Automated technical analysis only (not financial advice). Intraday bars are more sensitive to whipsaws and earnings/overnight gaps than daily close signals.",
            "",
        ]
    )
    return "\n".join(lines)


def post_discord(markdown: str) -> None:
    url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not url or not url.startswith("https://"):
        return
    payload = json.dumps({"content": markdown[:1950]}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "TradingView-MCP-Remote/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"Discord webhook warning: {exc}", file=os.sys.stderr)


def main() -> None:
    from chart_renderer import render_ticker_chart

    parser = argparse.ArgumentParser(description="Remote intraday Buy/Sell signal & risk scanner with charts")
    parser.add_argument("watchlists", nargs="*", help="Watchlist names (default: all in watchlists.json)")
    parser.add_argument("--interval", default="15m", help="Bar interval: 5m, 15m, 30m, 1h, or 1d (default: 15m)")
    parser.add_argument("--bars", type=int, default=90, help="Candles to render per chart (default: 90)")
    args = parser.parse_args()

    names, tickers = load_tickers(args.watchlists or None)
    qqq_ret20 = calc_qqq_return_20(interval=args.interval)
    stocks: list[dict[str, Any]] = []
    charts_dir = REPO_ROOT / "reports" / "charts"

    for sym in tickers:
        info, series = analyze_symbol(sym, interval=args.interval, qqq_ret20=qqq_ret20)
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
                bars=args.bars,
                signals=series["signals"],
                interval=args.interval,
            )
            if chart_file is not None:
                info["chart_path"] = str(chart_file)
        stocks.append(info)

    now = datetime.now().astimezone()
    md = build_markdown(names, stocks, now, args.interval)

    day_dir = REPO_ROOT / "reports" / now.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    dated = day_dir / f"{now.strftime('%H%M')}_remote_{args.interval}_report.md"
    latest = REPO_ROOT / "reports" / "latest_remote_report.md"
    dated.write_text(md, encoding="utf-8")
    latest.write_text(md, encoding="utf-8")

    post_discord(md)
    print(md)


if __name__ == "__main__":
    main()
