# TradingView Desktop 4.0.0 CDP, Internal APIs & Pine v6 Reference

Detailed reference gathered and verified live against `/Applications/TradingView.app` **v4.0.0** (`Chrome/156.0.8078.75`, Electron `38.2.2`, CDP `1.3`).

---

## 1. Project & File Inventory

- **MCP Server Root**: `<repo-root>/desktop/` (locally `/Users/thomasleung/.gemini/antigravity/scratch/tradingview-mcp/desktop/`)
  - `desktop/server.py` — Executable Python 3.12 MCP stdio server (JSON-RPC 2.0, newline-delimited).
  - `desktop/tv_mcp/cdp_client.py` — Pure-Python loopback HTTP + RFC 6455 WebSocket CDP client (rejects non-loopback hosts; default 45s timeout; handles fragmentation, ping/pong, event filtering).
  - `desktop/tv_mcp/mcp_server.py` — MCP protocol router (`2025-06-18`, `2025-03-26`, `2024-11-05`).
  - `desktop/tv_mcp/tradingview_tools.py` — 21 `tv_*` tool definitions and handlers (including `tv_watchlist_report`).
  - `desktop/scripts/watchlist_scanner.js` — In-page `mainSeries().bars()` OHLCV technical & risk scanner (batches `<= 7` tickers and restores original chart symbol in `finally`).
  - `desktop/scripts/generate_watchlist_report.py` — Standalone CLI generator writing `reports/YYYY-MM-DD/HHMM_tech_watchlist_report.md` and `reports/latest_report.md`.
  - `desktop/scripts/realtime_monitor.py` — Balanced 5-minute real-time monitor (2-scan confirm, 30-min cooldown, actionable macOS notifications).
  - `desktop/launch_tradingview.sh` — Launches/restarts TradingView with `--remote-debugging-port=9222 --remote-debugging-address=127.0.0.1`.
  - `desktop/tests/test_mcp_and_cdp.py` — `unittest` suite using a real loopback mock HTTP/WebSocket CDP server.
  - `remote/free_market_report.py` & `remote/chart_renderer.py` — Standalone `yfinance` + `pandas` + `matplotlib` remote scanner and dark candlestick PNG renderer.
  - `.agents/skills.json` — Portable workspace skill manifest (`"path": ".agents/skills"`).
- **Global Registration (Machine-Local)**:
  - MCP config: `~/.gemini/config/mcp_config.json` (`tradingview-desktop`)
  - Skill config: `~/.gemini/config/skills.json`
  - Scheduled Automation: `~/.gemini/config/sidecars/tech-watchlist-daily-report/sidecar.json` (`CRON_TZ=America/New_York 0 9,12,16,21 * * 1-5`, `--reuse-conversation`)

---

## 2. Verified `window.TradingViewApi` Patterns (v4.0.0)

### Multi-Pane Chart Control
```javascript
const api = window.TradingViewApi;
const count = api.chartsCount();          // e.g. 2 in a 2-pane layout
api.setActiveChart(1);                    // focus pane index (0-based)
const ch = api.chart(0);                  // or api.activeChart()
ch.symbol();                              // e.g. "BATS:AAPL"
ch.resolution();                          // e.g. "1D"
ch.setSymbol("NASDAQ:NVDA", () => {});    // async callback when symbol loads
ch.setResolution("1D", () => {});
ch.getAllStudies();                       // [{ id, name }, ...]
ch.removeEntity(studyId);                 // remove single study cleanly
```

### Direct Cloud Pine Script Compilation & Saving (`pineEditorApi`)
Does **not** require the Pine Editor UI panel to be open:
```javascript
const p = window.TradingViewApi.pineEditorApi();
const saved = await p.listSavedScripts();
// Create new script:
const resNew = await p.saveNewScript({ source: codeString, name: "My Script" });
// Update existing script:
const resUpd = await p.saveExistingScript({
  scriptIdPart: "USER;...",
  source: codeString,
  name: "My Script"
});
// Inspect compiler result:
// res.success       -> boolean (true when 0 compile errors)
// res.metaInfo.scriptIdPart -> "USER;<hex>"
// res.metaInfo.pine.version -> "1.0", "2.0", ...
// res.compileErrors.errors  -> [{ code, message, start, end }, ...]
// res.compileErrors.warnings -> [{ code, message, start, end }, ...]
```

### Reading Strategy Tester Metrics Without Opening Bottom Drawer (`reportData`)
```javascript
const ch = window.TradingViewApi.chart(0);
const model = ch._chartWidget.model().model();
for (const st of ch.getAllStudies()) {
  const entity = model.dataSourceForId(st.id);
  const rd = entity && typeof entity.reportData === "function" ? entity.reportData() : null;
  if (rd && rd.performance && rd.performance.all) {
    const all = rd.performance.all;
    // all.netProfitPercent (fraction, multiply by 100 for %)
    // all.percentProfitable (fraction, multiply by 100 for %)
    // all.profitFactor
    // all.totalTrades
    // rd.performance.maxStrategyDrawDownPercent (fraction, multiply by 100)
    // rd.performance.buyHoldReturnPercent (fraction, multiply by 100)
  }
}
```

### Watchlist Session Endpoints (Same-Origin `fetch`)
- **List all**: `GET https://www.tradingview.com/api/v1/symbols_list/all/` (`credentials: "include"`)
- **Create custom list**: `POST https://www.tradingview.com/api/v1/symbols_list/custom/` with JSON `{ "name": "Mag 7 Tech", "symbols": ["NASDAQ:AAPL", ...] }`

### Layout Save Helpers
- `window.TradingViewApi.getSaveChartService().saveChartSilently()` — saves layout changes without modal prompts.
- To rename a layout reliably in v4.0.0: click `[data-name="save-load-menu"]` → click `Rename…` → set the **last** `<input>` value via `HTMLInputElement.prototype.value` descriptor + dispatch `input`/`change` → click `Save`.

---

## 3. TradingView 4.0.0 DOM Changes & Gotchas

1. **Legend Attributes**: Changed from `data-name="legend-source-item"` (v2.x) to `data-qa-id="legend-source-item"` and `data-qa-id="legend-series-item"`. Always query both for backward compatibility.
2. **Pine `table.new` Rendering**: Pine tables render on HTML5 `<canvas>`, **not** DOM `<table>`/`<td>` elements. Verify dashboards visually with `tv_screenshot`.
3. **Indicators Dialog (`My scripts`)**: Script rows inside `[data-name="indicators-dialog"]` render via virtualized/portal containers; locate visible script titles by text + `getBoundingClientRect()` (`width > 0`) and dispatch real CDP mouse clicks (`Input.dispatchMouseEvent`).
4. **Create Alert Flow**:
   - Clicking `button[aria-label="Create alert"]` opens **AI alerts BETA** first; click `Create manually` to open the Condition modal.
   - When searching dropdown options for a script name, **exclude `[class*="widgetbar-pages"]` (the right sidebar)** and enforce `rect.x < 700`. Otherwise, a query for `"Mag 7 Triple Consensus"` can match an existing alert card in the right sidebar (`x ≈ 880`), leaving the modal stuck on `Price Crossing`!
   - Always assert `dialog.innerText` contains both the script name and `"Any alert() function call"` before clicking `Create`.

---

## 4. Pine Script v6 Compiler Pitfalls Caught Live

1. **`CE10275` / `CE10123` on `input.time`**:
   - `timestamp("2020-01-01T00:00:00Z")` fails (`unrecognized datetime format`).
   - `timestamp(2020, 1, 1, 0, 0)` returns `simple int`, which fails `input.time` (`const int` required).
   - **Use**: `input.time(timestamp("01 Jan 2020 00:00 +0000"), "Backtest Start Date")`.
2. **`CW10002` Consistency Warnings**:
   - Calling `ta.crossover(...)`, `ta.crossunder(...)`, `ta.lowest(...)`, or `ta.highest(...)` inside short-circuit `and`/`or` expressions triggers `CW10002` because historical series buffers may skip bars.
   - **Always assign series functions to top-level variables first**, then reference the booleans/floats in conditionals.
3. **`alertcondition()` in `strategy()`**:
   - Disallowed in `strategy()` scripts; use `alert(msg, alert.freq_once_per_bar_close)` and `alert_message=msg` on `strategy.entry` / `strategy.exit` / `strategy.close`.

---

## 5. Magnificent 7 Live Inventory (Account `thomashkg`)

- **Saved Layout**: `Mag 7 Strategies` (2 panes, Symbol Sync enabled, `1D` default)
  - Pane 0: `Mag 7 #3 - BB RSI Regime (v6)`
  - Pane 1: `Mag 7 Triple Consensus + Alerts (v6)` (v4.0, bottom-right dashboard)
- **Custom Watchlist**: `Mag 7 Tech` (`id: 361819539`) — `NASDAQ:AAPL`, `NASDAQ:MSFT`, `NASDAQ:NVDA`, `NASDAQ:GOOG`, `NASDAQ:AMZN`, `NASDAQ:META`, `NASDAQ:TSLA`
- **Saved Cloud Scripts (`My scripts`)**:
  - `Mag 7 #1 - EMA Pullback (v6)` — `USER;6bd54f1183994197ace152e8ceab84a6` (`pine/mag7_01_ema_pullback.pine`)
  - `Mag 7 #2 - Supertrend Confluence (v6)` — `USER;3355cc92348b4af4975f395e86d10b67` (`pine/mag7_02_supertrend_confluence.pine`)
  - `Mag 7 #3 - BB RSI Regime (v6)` — `USER;ef53d3a1f83b4eb0b72088294c7f68eb` (`pine/mag7_03_bb_rsi_regime.pine`)
  - `Mag 7 Triple Consensus + Alerts (v6)` — `USER;b4b01c33c18141baa71f426df51de649` (`pine/mag7_04_triple_consensus_alerts.pine`)
- **Active Alerts (7/20 slots)**: `AAPL`, `MSFT`, `NVDA`, `GOOG`, `AMZN`, `META`, `TSLA` (`1D`, `Mag 7 Triple Consensus + Alerts (v6): Any alert() function call`, expiring ~1 month after creation on Essential).
