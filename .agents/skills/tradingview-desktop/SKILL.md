---
name: tradingview-desktop
description: >-
  Use this skill whenever the user asks to inspect, automate, backtest, build Pine Script
  indicators or strategies, manage watchlists or chart layouts, or configure alerts in the
  local TradingView Desktop macOS application via the local Ruby TradingView MCP server
  and Chrome DevTools Protocol (CDP).
---

# TradingView Desktop Automation & Strategy Skill

Operational runbook for controlling `/Applications/TradingView.app` (v4.0.0+, Electron/Chromium) on macOS using the zero-dependency Python 3.12 MCP server (`server.py` in this repository; installed locally at `/Users/thomasleung/.gemini/antigravity/scratch/tradingview-mcp/server.py`).

For detailed `window.TradingViewApi` methods, Pine Script v6 compiler rules, DOM selectors, and the Magnificent 7 setup inventory, read [references/pine-v6-and-cdp-patterns.md](./references/pine-v6-and-cdp-patterns.md).

---

## 1. Environment & Connectivity Workflow

1. **Runtime Reality on This Mac**:
   - Standalone CPython **3.12.16** is installed via `uv` at `~/.local/bin/python3` (`~/.local/bin/python` also symlinked; added to `~/.zshrc`). Apple's `/usr/bin/python3` shim is broken due to missing `xcrun`.
   - Always invoke the MCP server and scripts with `~/.local/bin/python3` (zero pip dependencies required).
   - Loopback TCP (`127.0.0.1:9222`) and `pgrep` require running outside the terminal sandbox (`BypassSandbox: true`) when invoking `server.py` from shell commands; native MCP calls mounted via `~/.gemini/config/mcp_config.json` connect directly.
2. **Check Status First**:
   - Call `tv_status` (or invoke `/Users/thomasleung/.gemini/antigravity/scratch/tradingview-mcp/server.py` over stdio).
   - Verify `cdp_connected: true` on `http://127.0.0.1:9222`.
3. **Launch / Restart with Loopback-Only CDP**:
   - If `cdp_connected` is `false`, call `tv_launch` with `{"restart": true}` or run:
     `/Users/thomasleung/.gemini/antigravity/scratch/tradingview-mcp/launch_tradingview.sh --restart`
   - **Security Rule**: Always pass `--remote-debugging-address=127.0.0.1` alongside `--remote-debugging-port=9222`. Never bind CDP to `0.0.0.0`.

---

## 2. Core Workflows

### A. Authoring & Compiling Pine Script v6 (`0 errors, 0 warnings`)
1. Save a local `.pine` copy in `/Users/thomasleung/.gemini/antigravity/scratch/tradingview-mcp/pine/`.
2. Enforce non-repainting and realistic backtest settings:
   - Gate signal emissions and `alert()` calls with `barstate.isconfirmed`.
   - Include realistic friction in `strategy(...)`: `commission_type=strategy.commission.percent, commission_value=0.05, slippage=1`.
   - In `strategy()`, use `alert()` and `alert_message=` on orders (`alertcondition()` is only valid in `indicator()`).
   - Pass `const int` dates to `input.time`, e.g. `timestamp("01 Jan 2020 00:00 +0000")` (not `timestamp(2020, 1, 1, 0, 0)`).
   - Hoist `ta.crossover`, `ta.crossunder`, `ta.lowest`, and `ta.highest` to top-level variables so they execute on every bar (eliminates `CW10002` warnings).
3. Call `tv_save_pine_script` (`name`, `code`, optional `script_id`) to compile and save directly to TradingView cloud via `TradingViewApi.pineEditorApi()`.
   - Confirm `success: true`, `errors: []`, and `warnings: []` before adding to a chart.
   - When compiling 3+ scripts sequentially, set `TV_CDP_TIMEOUT=45`.

### B. Running Real Backtests Across Tickers
1. Add the compiled strategy to a pane via **Indicators (`[data-name="open-indicators-dialog"]`) → My scripts**.
2. Switch tickers with `tv_set_symbol` (wait ~1.5–2.0s after `setSymbol` callback for backtest recalculation).
3. Call `tv_get_strategy_metrics`, which reads `entity.reportData()` directly from TradingView's internal model (even when the Strategy Tester drawer is collapsed) and returns `net_profit_pct`, `win_rate_pct`, `profit_factor`, `total_trades`, `max_drawdown_pct`, and `buy_hold_return_pct`.

### C. Managing Watchlists & Chart Layouts
1. **Check Plan Limits Before Mutating Layouts**:
   - The logged-in account (`thomashkg`, **Essential** plan) allows **5 active saved layouts**, **2 charts per tab**, **5 indicators per chart**, and **20 active technical alerts** (watchlist-wide alerts require Premium).
   - **Never overwrite or delete an existing saved layout without explicit user confirmation.** Ask first via `ask_question`.
2. **Watchlists**:
   - Use `tv_list_watchlists` and `tv_create_watchlist` to inspect or create custom symbol lists via `/api/v1/symbols_list/` without disturbing existing lists.
   - Enable **Symbol** syncing in `Layout setup` (`[data-qa-id="layouts-menu-button"]`) on 2-pane layouts so clicking any watchlist symbol updates both panes together.
3. **Visual Verification**:
   - Always call `tv_screenshot` and inspect the PNG after layout or dashboard edits (e.g., place Pine `table.new` dashboards at `position.bottom_right` with `size.tiny` so they do not overlap top-left OHLC/legend headers in narrow 2-pane views).

### D. Creating Verified Technical Alerts
1. To conserve the 20-alert Essential limit across multiple tickers and strategies, combine multi-strategy logic into a single `indicator()` that calls `alert(..., alert.freq_once_per_bar_close)` for both **Strong Buy** and **Strong Sell** (1 alert slot per ticker instead of 2×N).
2. In TradingView 4.0.0, clicking `[aria-label="Create alert"]` opens an **AI alerts BETA** popover first—click **`Create manually`** to open the standard Condition dialog.
3. When selecting the script in the `Condition` dropdown via CDP:
   - **Exclude the right sidebar** (`!sidebar.contains(el)` and `rect.x < 700`) so the selector never clicks an existing alert row in the Alerts panel.
   - **Assert before clicking `Create`**: verify the dialog text contains both your script name and `"Any alert() function call"` so it never silently falls back to a `Price Crossing` alert.
4. Call `tv_get_alerts` afterward to confirm every target ticker shows `Active` with the expected script condition.

### E. Watchlist Buy/Sell & Risk Level Reporting (9am / 12pm / 4pm / 9pm Schedule)
When generating an on-demand or scheduled Buy/Sell & Risk report across watched stocks (default: `"Mag 7 Tech"` + `"Tech"` combined, 14 unique tickers):
1. **Ensure Connectivity**: Call `tv_status`; if `cdp_connected` is `false`, call `tv_launch` (`{"restart": true, "wait_seconds": 20}`).
2. **Fetch Deduplicated Watchlist Tickers**:
   - Call `tv_watchlist_report` (if mounted after MCP reload), **or** call `tv_list_watchlists` to collect unique non-header (`!sym.startsWith("###")`) tickers from `"Mag 7 Tech"` and `"Tech"`, read [scripts/watchlist_scanner.js](../../../scripts/watchlist_scanner.js), and run it via `tv_evaluate_js` in batches of `<= 7` symbols (`(<scanner_js>)(["NASDAQ:AAPL", ...])`) so each batch finishes well inside CDP timeouts and restores the original chart symbol.
   - From CLI / Git clone, [scripts/generate_watchlist_report.py](../../../scripts/generate_watchlist_report.py) performs the exact same scan and writes the Markdown report directly.
3. **3-Strategy Consensus Advice Rubric (`-3` to `+3`)**:
   - `score == +3`: **`STRONG BUY (3/3)`** (downgrade to **`HOLD (OVERBOUGHT 3/3)`** if `RSI(14) >= 75`)
   - `score == +2`: **`BUY (2/3)`** (downgrade to **`HOLD (EXTENDED 2/3)`** if `RSI(14) >= 75`)
   - `score == +1`: **`HOLD / BUY DIPS (1/3)`**
   - `score == 0`:  **`HOLD / WAIT (0/3)`**
   - `score == -1`: **`CAUTION / TRIM (-1/3)`**
   - `score == -2`: **`SELL (-2/3)`**
   - `score == -3`: **`STRONG SELL (-3/3)`**
4. **Quantitative Risk Level Rubric (`LOW` / `MODERATE` / `HIGH` / `EXTREME`)**:
   - **Volatility (`ATR(14) / Close`)**: `>= 4.5%` (+3 pts), `3.0%–4.49%` (+2 pts), `2.0%–2.99%` (+1 pt), `< 2.0%` (0 pts)
   - **200D EMA Position**: `Close < EMA200` (+2 pts, broken macro trend), `> +25%` above `EMA200` (+1 pt, pullback risk)
   - **RSI(14) Extreme**: `RSI >= 75` or `RSI <= 28` (+1 pt)
   - **Mapping**: `0–1` = **`LOW`**, `2–3` = **`MODERATE`**, `4` = **`HIGH`**, `5+` = **`EXTREME`**.
5. **Report Deliverable & Delta Comparison**:
   - Save every report to `reports/YYYY-MM-DD/HHMM_tech_watchlist_report.md` and overwrite `reports/latest_report.md`.
   - Read the previous `reports/latest_report.md` before overwriting (or compare against the prior message in the rolling `--reuse-conversation` thread) and highlight **any signal upgrades/downgrades, risk-level shifts, or >2% intraday moves** since the prior 9am / 12pm / 4pm / 9pm check.
   - Note time-of-day context: `9:00 AM ET` = pre-market / prior close baseline (regular open is 9:30 AM ET; opening 15–30 min has wide spreads), `12:00 PM ET` = midday intrabar (`1D` bar still unconfirmed!), `4:00 PM ET` = **official daily bar close** (authoritative confirmation bar for daily swing signals), `9:00 PM ET` = post-close / after-hours review & next-day plan.

---

## 3. Mandatory Risk & Safety Checklist

Always surface and respect these risks when building or modifying TradingView setups:

1. **Financial & Backtest Risks**:
   - **No Guaranteed Profits**: Never claim a strategy guarantees returns or "always wins." Always present Profit Factor, Win Rate, Max Drawdown, Trade Count, and Buy & Hold benchmark side-by-side.
   - **Regime & Bull-Market Bias**: Long-biased tech strategies tested over 2020–2026 benefit from a historic mega-cap bull run and can still lag Buy & Hold in raw return while reducing drawdown—or suffer losses in prolonged bear/choppy markets.
   - **Execution & Earnings Gap Risk**: Daily bar-close backtests fill on the next open (`slippage=1`, `0.05%` commission) and cannot eliminate overnight earnings gap slippage. Warn users about binary earnings events.
   - **Repainting & Overfitting**: Never use lookahead (`request.security` without non-repainting guards or unconfirmed intrabar triggers for historical claims). Keep indicator parameters canonical rather than curve-fitted per ticker.
2. **Account & Plan Operational Risks**:
   - **Alert Expiration**: On TradingView Essential, alerts expire after ~1 month (e.g. 30 days from creation) and stop firing unless renewed. Always remind the user of the expiration date.
   - **Alert Spam / Churn**: Use state latching + bar cooldowns in Pine consensus scripts so sideways chop does not fire repeated duplicate alerts.
   - **Irreversible Layout / Alert Edits**: Confirm before replacing any of the 5 active layout slots or deleting user-created alerts/scripts.
3. **Security & Technical Fragility Risks**:
   - **Authenticated CDP Port Exposure**: Port `9222` controls a live, logged-in TradingView session (and potentially connected brokers if Paper/Live Trading is linked). Keep CDP strictly on `127.0.0.1`, and **never place live brokerage orders** unless explicitly instructed and confirmed.
   - **Undocumented TradingView Internals**: `window.TradingViewApi`, `reportData()`, and `data-qa-id` attributes are internal to TradingView Desktop and can change on app auto-updates (e.g. `2.14.0` → `4.0.0` changed `data-name="legend-source-item"` to `data-qa-id="legend-source-item"`). Fall back to `tv_screenshot` + `tv_evaluate_js` to inspect and adapt selectors when needed.
   - **UI Mode Side Effects**: Accidentally toggling **Bar Replay** adds a temporary `"Unnamed Study"` and shifts vertical coordinates; exit Replay mode and collapse temporary drawers when finishing.
