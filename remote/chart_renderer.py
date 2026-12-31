"""TradingView-style dark-theme PNG candlestick chart generator (matplotlib)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd


def render_ticker_chart(
    sym: str,
    df: pd.DataFrame,
    ema50: pd.Series,
    ema200: pd.Series,
    upper_bb: pd.Series,
    lower_bb: pd.Series,
    st_val: pd.Series,
    st_dir: pd.Series,
    rsi: pd.Series,
    info: dict[str, Any],
    out_path: Path,
    bars: int = 90,
) -> Path | None:
    """Render a TradingView-style dark candlestick + overlay + RSI PNG chart."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Rectangle
    except ImportError:
        return None

    tail = df.iloc[-bars:].copy()
    e50 = ema50.iloc[-bars:].values
    e200 = ema200.iloc[-bars:].values
    ubb = upper_bb.iloc[-bars:].values
    lbb = lower_bb.iloc[-bars:].values
    stv = st_val.iloc[-bars:].values
    std = st_dir.iloc[-bars:].values
    rsv = rsi.iloc[-bars:].values

    x = list(range(len(tail)))
    bg = "#131722"
    grid = "#2a2e39"
    fg = "#d1d4dc"
    bull = "#26a69a"
    bear = "#ef5350"

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(10, 6), gridspec_kw={"height_ratios": [3.2, 1.0]}, sharex=True
    )
    try:
        fig.patch.set_facecolor(bg)
        for ax in (ax1, ax2):
            ax.set_facecolor(bg)
            ax.tick_params(colors=fg, labelsize=8)
            ax.grid(color=grid, linestyle="--", linewidth=0.5, alpha=0.7)
            for spine in ax.spines.values():
                spine.set_color(grid)

        opens = tail["Open"].values
        highs = tail["High"].values
        lows = tail["Low"].values
        closes = tail["Close"].values
        for i in x:
            color = bull if closes[i] >= opens[i] else bear
            ax1.plot([i, i], [lows[i], highs[i]], color=color, linewidth=0.9, zorder=2)
            body_low = min(opens[i], closes[i])
            body_h = max(abs(closes[i] - opens[i]), (highs[i] - lows[i]) * 0.015, closes[i] * 0.001)
            ax1.add_patch(Rectangle((i - 0.3, body_low), 0.6, body_h, facecolor=color, edgecolor=color, zorder=3))

        ax1.fill_between(x, lbb, ubb, color="#7e57c2", alpha=0.10, label="BB (20,2)")
        ax1.plot(x, ubb, color="#7e57c2", linewidth=0.8, alpha=0.6)
        ax1.plot(x, lbb, color="#7e57c2", linewidth=0.8, alpha=0.6)
        ax1.plot(x, e50, color="#ff9800", linewidth=1.2, label="EMA 50")
        ax1.plot(x, e200, color="#2196f3", linewidth=1.5, label="EMA 200")

        # Supertrend colored segments (break cleanly across flips)
        for i in range(1, len(x)):
            if pd.isna(stv[i]) or pd.isna(stv[i - 1]) or std[i] != std[i - 1]:
                continue
            sc = bull if std[i] < 0 else bear
            ax1.plot([i - 1, i], [stv[i - 1], stv[i]], color=sc, linewidth=1.4, zorder=4)

        stop = info.get("suggested_atr_stop")
        if stop is not None and stop > 0:
            ax1.axhline(stop, color="#ef5350", linestyle=":", linewidth=1.0, alpha=0.85, label=f"2.5x ATR Stop ${stop}")

        title = (
            f"{sym}  ${info['price']} ({info['change_pct']:+.2f}%)   |   "
            f"{info['advice']}   |   Risk: {info['risk_level']}   |   RSI: {info['rsi_14']}"
        )
        ax1.set_title(title, color="#ffffff", fontsize=11, fontweight="bold", loc="left", pad=10)
        ax1.legend(loc="upper left", facecolor="#1e222d", edgecolor=grid, labelcolor=fg, fontsize=7.5, ncol=4)
        ax1.set_ylabel("Price ($)", color=fg, fontsize=8.5)

        ax2.plot(x, rsv, color="#ab47bc", linewidth=1.2)
        ax2.axhline(70, color=bear, linestyle="--", linewidth=0.7, alpha=0.7)
        ax2.axhline(50, color=fg, linestyle=":", linewidth=0.6, alpha=0.4)
        ax2.axhline(30, color=bull, linestyle="--", linewidth=0.7, alpha=0.7)
        ax2.set_ylim(0, 100)
        ax2.set_ylabel("RSI (14)", color=fg, fontsize=8.5)

        step = max(1, len(tail) // 7)
        tick_idx = list(range(0, len(tail), step))
        tick_labels = [tail.index[i].strftime("%b %d") if hasattr(tail.index[i], "strftime") else str(i) for i in tick_idx]
        ax2.set_xticks(tick_idx)
        ax2.set_xticklabels(tick_labels, rotation=0, color=fg, fontsize=7.5)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.tight_layout()
        fig.savefig(out_path, dpi=130, facecolor=bg)
    finally:
        plt.close(fig)
    return out_path
