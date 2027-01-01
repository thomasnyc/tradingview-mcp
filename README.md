> **English** | [繁體中文](./README.zh-TW.md)

# TradingView Desktop MCP Server & Magnificent 7 Strategy Suite

> **No Coding Required:** You can ask **Antigravity** to run, inspect, update, and generate all reports and TradingView setups for you in plain English — you do **not** need to open or edit any code yourself.

A **zero-dependency Python 3.12 MCP server** and **cloud stock-report suite** that watches the **Mag 7 Tech** watchlist, evaluates a **3-layer weighted consensus architecture** (**Entry:** `25%` AVWAP+Vol · `25%` Supertrend+MACD · `15%` RS vs QQQ · `15%` BB+RSI · `10%` Squeeze/VCP · `10%` EMA Pullback; **Risk Gate:** Earnings proximity; **Exit:** Trailing Supertrend/AVWAP exit after TP1), and generates clear **Buy / Hold / Sell, Signal Timestamp, Take Profit / Stop Loss & Risk Level** reports 4 times a day (**9am, 12pm, 4pm, 9pm ET**).

---

## Plain-English Summary (Start Here!)

This project helps you track tech stocks using rules instead of guesswork. It has **two ways to run**:

1. **`remote/` (Default — Antigravity Remote / Mobile Friendly, No TradingView Needed):** Runs `remote/free_market_report.py` + `remote/chart_renderer.py` using free Yahoo Finance data (`yfinance`). Four times every weekday (**9am, 12pm, 4pm, 9pm ET**), it generates a Buy/Sell & Risk report **plus dark TradingView-style PNG candlestick charts** directly inside **one rolling Antigravity conversation** so you can review everything on your phone.
2. **`desktop/` (Optional — Local TradingView Desktop on Mac):** Connects Antigravity directly to your local **TradingView Desktop** app over a secure local port (`127.0.0.1:9222`). It can read live charts, take screenshots, save/compile **Pine Script v6** strategies, run real **Strategy Tester** backtests, manage watchlists, and inspect alerts.

> **Safety Rule Included:** [AGENTS.md](./AGENTS.md) and `.agents/rules/protect-existing-state.md` explicitly forbid the agent or MCP server from modifying or deleting any existing settings, profile, layouts, watchlists, alerts, Pine scripts, or chats without your confirmation.

---

## Workflow Diagrams

### 1. Remote Workflow (`remote/` — Default, No TradingView Needed)

```mermaid
flowchart LR
    T["Mon-Fri Schedule<br/>9am / 12pm / 4pm / 9pm ET"] --> WL["Read Watchlists<br/>remote/watchlists.json"]
    WL --> YF["Fetch Free 1D Data<br/>yfinance (18 months)"]
    YF --> ENG["Run 3-Strategy Engine<br/>1. EMA Pullback<br/>2. Supertrend + MACD<br/>3. BB + RSI + Volume"]
    ENG --> RISK["Score Consensus (-3 to +3)<br/>+ Risk Level & 2.5x ATR Stop"]
    RISK --> CH["Render Dark Charts<br/>remote/chart_renderer.py"]
    CH --> OUT["Post Report + Charts<br/>to Rolling Antigravity Chat<br/>(Readable on Phone)"]
```

### 2. Desktop Workflow (`desktop/` — Optional, Local TradingView Desktop on Mac)

```mermaid
flowchart LR
    TV["TradingView Desktop App<br/>launched on 127.0.0.1:9222"] --> MCP["Python MCP Server<br/>desktop/server.py (21 tools)"]
    MCP --> PINE["Compile & Save<br/>5 Pine Script v6 Files"]
    MCP --> BT["Run Real Strategy Tester<br/>Backtests (reportData)"]
    MCP --> SCAN["Scan Live Chart Bars<br/>watchlist_scanner.js"]
    SCAN --> OUT["Live TradingView Alerts<br/>+ Mag 7 Strategies Layout<br/>+ reports/latest_report.md"]
```

---

## Same Strategies & Tests on Both Versions?

| Question | `remote/` (Default) | `desktop/` (Optional) |
| --- | --- | --- |
| **Same 4-Engine Weighted Signal Logic?** | **Yes** — AVWAP+Vol (`30%`) + Supertrend/MACD (`30%`) + BB/RSI (`20%`) + EMA Pullback (`20%`), `-100%` to `+100%` | **Yes** — identical 4-engine weighted consensus (`-100%` to `+100%`) |
| **Action Thresholds** | `≥ +80%` Strong Buy · `≥ +60%` Buy · `-59%..+59%` Hold/Caution · `≤ -60%` Sell · `≤ -80%` Strong Sell | Identical |
| **Same Risk Level Rubric?** | **Yes** — `LOW` / `MODERATE` / `HIGH` / `EXTREME`, `2.5× ATR` stop, `RSI >= 75` cap | **Yes** — identical risk scoring and stop rules |
| **Full Historical Backtests?** | No — live daily scanning & charts only (18 months of bars) | **Yes** — real TradingView Strategy Tester (2020–2026, `0.05%` commission, `1` tick slippage, Profit Factor, Win Rate, Max DD) across all 5 Pine scripts |
| **Data Feed** | Yahoo Finance (`yfinance`, free, no account) | TradingView `BATS` feed (requires Free or Essential account) |

> **Small Data Note:** TradingView's `BATS` feed and Yahoo Finance (`yfinance`) can differ by a few cents on close/volume, so borderline RSI or MACD signals may occasionally flip slightly earlier on one than the other.

---

## Beginner Install Guide (Copy & Paste)

### Option A: Remote Antigravity Host (Default — Recommended for Mobile & Friends)
1. **Clone the repo on your always-on Antigravity host** (or local Mac):
   ```bash
   git clone https://github.com/thomasnyc/tradingview-mcp.git
   cd tradingview-mcp
   ```
2. **Test the remote scanner & chart renderer once:**
   ```bash
   uv run --with yfinance --with pandas --with matplotlib python3 remote/free_market_report.py
   ```
3. *(Optional)* Edit `remote/watchlists.json` to add or remove stock tickers.
4. **Enable the rolling mobile automation** (**`Tech Watchlist 4x-Daily Buy/Sell & Risk Report`**) in the Antigravity Automations dashboard. Every run (**Mon–Fri 9am, 12pm, 4pm, 9pm ET**) posts the full Buy/Sell & Risk table and dark candlestick charts (`reports/charts/<TICKER>.png`) into one rolling conversation readable on your phone.

### Option B: Local Desktop Version (Mac + TradingView Desktop — ~5 Minutes)
1. **Install Python 3.12** (if you don't have it) using `uv`:
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ~/.local/bin/uv python install 3.12
   ```
2. **Download the project:**
   ```bash
   git clone https://github.com/thomasnyc/tradingview-mcp.git
   cd tradingview-mcp
   ```
3. **Launch TradingView Desktop with local debugging enabled** (safe loopback-only `127.0.0.1`):
   ```bash
   ./desktop/launch_tradingview.sh --restart
   ```
4. **Add the Pine Script v6 dashboard to TradingView Desktop:**
   - Open **TradingView Desktop** → **Pine Editor** → open or paste [`desktop/pine/mag7_07_weighted_3layer_dashboard.pine`](./desktop/pine/mag7_07_weighted_3layer_dashboard.pine) → click **Save** → click **Add to chart** *(or ask Antigravity to save it directly into your **My scripts** via `tv_save_pine_script`)*.
   - All 7 ready-to-use `.pine` files live in `desktop/pine/` (`mag7_01` through `mag7_07`).
5. **Verify everything works:**
   ```bash
   python3 -m unittest discover -s desktop/tests -v
   python3 desktop/scripts/generate_watchlist_report.py
   ```
5. **Connect to Antigravity:** Add the `mcpServers` block from *Cloning from Git & Registering in Antigravity* below (pointing `args` to `<YOUR_PATH>/desktop/server.py`), then reload Antigravity.

### Updating TradingView Desktop (2-Panel Dashboard Setup)
1. **Save the unified Pine Script v6 dashboard to My scripts:**
   - Open **TradingView Desktop** → **Pine Editor** → paste [`desktop/pine/mag7_07_weighted_3layer_dashboard.pine`](./desktop/pine/mag7_07_weighted_3layer_dashboard.pine) → click **Save** (or ask Antigravity to save it via `tv_save_pine_script`).
2. **Recommended 2-panel `1D` layout:**
   - **Left Panel (`1D`):** **Indicators** → **Personal** → **My scripts** → **`Mag 7 Weighted 3-Layer Dashboard (v6)`** (shows weighted score `-100%..+100%`, `EMA 50/200`, Anchored VWAP, Supertrend, `BUY`/`SELL` labels, and the top-right 11-row table with `TP1`, `TP2`, `Stop`, and `Trail Exit`).
   - **Right Panel (`1D`):** **`Mag 7 #3 - BB RSI Regime (v6)`** (for pullback confirmation; keep both panes synced to the **`Mag 7 Tech`** watchlist).
3. **Syncing updates after pulling from Git:**
   - Run `git pull`, reopen the updated `.pine` file in **Pine Editor**, click **Save** (or re-run `tv_save_pine_script` with explicit confirmation), and click **Save layout** in TradingView.

#### How to Read & Use Both Panels Together
1. **Left Panel (`1D` — `Mag 7 Weighted 3-Layer Dashboard (v6)`):** Start here for the big-picture decision.
   - Check the top-right table's **overall score**: `≥ +80%` **STRONG BUY**, `≥ +60%` **BUY**, `-59%..+59%` **HOLD / CAUTION**, `≤ -60%` **SELL**, `≤ -80%` **STRONG SELL**.
   - Check the **6 engine rows** to see *why* it fired (`AVWAP+Vol`, `ST+MACD`, `RS vs QQQ`, `BB+RSI`, `Squeeze/VCP`, `EMA Pullback`).
   - Note your **4 key price levels**: `TP1 (1.5× ATR)`, `TP2 (3.0× ATR)`, `Stop (2.5× ATR)`, and **`Trail Exit (ST/AVWAP)`**.
2. **Right Panel (`1D` — `Mag 7 #3 - BB RSI Regime (v6)`):** Use this as your second confirmation before acting.
   - Look for pullback entries that agree with the Left Panel rather than chasing extended candles.
   - If the Left Panel says **BUY** and the Right Panel confirms a healthy pullback/trend, the setup is higher conviction. If they disagree, wait or reduce size.
3. **30-Second Daily Routine:**
   - Click through the 7 stocks in **`Mag 7 Tech`** (`AAPL`, `MSFT`, `NVDA`, `GOOG`, `AMZN`, `META`, `TSLA`) in the right sidebar — both panes stay synced.

---

## Project Structure

```text
tradingview-mcp/
├── desktop/                                  # Local TradingView Desktop (CDP / MCP) version
│   ├── server.py                             # Executable Python 3.12 MCP stdio entry point (JSON-RPC 2.0)
│   ├── launch_tradingview.sh                 # Launches/restarts TradingView with loopback-only CDP
│   ├── tv_mcp/
│   │   ├── __init__.py
│   │   ├── cdp_client.py                     # Pure-Python HTTP + RFC 6455 WebSocket CDP client (127.0.0.1 only)
│   │   ├── mcp_server.py                     # MCP protocol handler (2025-06-18, 2025-03-26, 2024-11-05)
│   │   └── tradingview_tools.py              # 21 TradingView Desktop MCP tools
│   ├── pine/                                 # 7 TradingView Pine Script v6 strategies & indicators
│   │   ├── mag7_01_ema_pullback.pine
│   │   ├── mag7_02_supertrend_confluence.pine
│   │   ├── mag7_03_bb_rsi_regime.pine
│   │   ├── mag7_04_triple_consensus_alerts.pine
│   │   ├── mag7_05_squeeze_adx_supertrend.pine
│   │   ├── mag7_06_martin_luk_vcp_avwap.pine
│   │   └── mag7_07_weighted_3layer_dashboard.pine
│   ├── scripts/
│   │   ├── watchlist_scanner.js              # Fast mainSeries().bars() 3-engine Buy/Sell & Risk scanner
│   │   └── generate_watchlist_report.py      # Local CLI report generator -> reports/
│   └── tests/
│       └── test_mcp_and_cdp.py               # unittest suite (mock HTTP/WebSocket CDP + stdio e2e test)
├── remote/                                   # Cloud / No-Laptop version (GitHub Actions + yfinance)
│   ├── free_market_report.py                 # Standalone 3-engine Buy/Sell & Risk scanner (no TradingView needed)
│   ├── requirements.txt                      # yfinance, pandas
│   └── watchlists.json                       # Configurable Mag 7 Tech + Tech ticker lists
├── .github/
│   └── workflows/
│       └── daily_report.yml                  # Scheduled Mon-Fri 9am/12pm/4pm/9pm ET cloud workflow
├── reports/
│   └── .gitkeep                              # Output folder for dated & latest Markdown stock reports
├── .agents/
│   ├── skills.json                           # Workspace-relative skill manifest for Git portability
│   └── skills/
│       └── tradingview-desktop/
│           ├── SKILL.md                      # Agent operational skill, 4x-daily report guide & risk checklist
│           └── references/
│               └── pine-v6-and-cdp-patterns.md
├── .gitignore                                # Ignores generated reports/* (keeps reports/.gitkeep) & .DS_Store
└── README.md
```

## Desktop Version vs. Remote Version

| Feature | `desktop/` (Local TradingView) | `remote/` (Cloud / GitHub Actions) |
| --- | --- | --- |
| **Requires Laptop On?** | Yes (runs on your Mac) | **No** (runs 24/7 on GitHub Actions) |
| **Requires TradingView Account?** | Yes (Free or Essential) | **No** (uses free `yfinance` data) |
| **Pine Script Compilation & Live Backtests** | **Yes** (real Strategy Tester `reportData`) | No (signals & risk scoring only) |
| **Live Chart Screenshots & Watchlist Sync** | **Yes** (21 `tv_*` MCP tools) | No |
| **Native TradingView Push Alerts** | Yes (7/20 on Essential; capped on Free) | Optional Discord webhook (`DISCORD_WEBHOOK_URL`) + Actions artifact |
| **4x-Daily Buy/Sell & Risk Reports** | `desktop/scripts/generate_watchlist_report.py` | `remote/free_market_report.py` (auto-run via `.github/workflows/daily_report.yml`) |
| **Python Dependencies** | Zero (stdlib only) | `yfinance`, `pandas` (`remote/requirements.txt`) |

---

## Why Zero-Dependency Python 3.12?

Standalone CPython **3.12.16** is installed cleanly in user space via `uv` (`~/.local/bin/python3`, added to `~/.zshrc`), bypassing macOS's broken `/usr/bin/python3` Command Line Tools shim with zero `sudo` and zero third-party `pip` dependencies.

---

## Quick Start

### 1. Launch TradingView Desktop with Loopback Remote Debugging

TradingView Desktop is an Electron app and must be started with `--remote-debugging-port=9222` to expose CDP locally. `launch_tradingview.sh` binds strictly to `127.0.0.1` so the debug port is never exposed on your network:

```bash
./desktop/launch_tradingview.sh --restart
```

Verify CDP manually:

```bash
curl http://127.0.0.1:9222/json/version
```

### 2. Cloning from Git & Registering in Antigravity

When cloning this repository onto a macOS machine with `/Applications/TradingView.app` installed:

1. **Workspace Skill Discovery (Automatic)**: Opening the cloned repository as your workspace automatically loads `.agents/skills.json` → `.agents/skills/tradingview-desktop/SKILL.md`.
2. **Global MCP Server (`~/.gemini/config/mcp_config.json`)** — replace `<PATH_TO_REPO>` with your clone path (currently `/Users/thomasleung/.gemini/antigravity/scratch/tradingview-mcp`):
  ```json
  {
    "mcpServers": {
      "tradingview-desktop": {
        "command": "~/.local/bin/python3",
        "args": [
          "<PATH_TO_REPO>/desktop/server.py"
        ],
        "env": {
          "TV_CDP_HOST": "127.0.0.1",
          "TV_CDP_PORT": "9222"
        }
      }
    }
  }
  ```
3. **Global Skill Discovery (`~/.gemini/config/skills.json`, optional outside workspace)**:
  ```json
  {
    "entries": [
      {
        "path": "<PATH_TO_REPO>/.agents/skills"
      }
    ]
  }
  ```

Reload Antigravity (or check **Additional Options (...) → MCP Servers**) to mount all 21 `tv_*` tools natively.

### 3. Run Unit & End-to-End Tests

```bash
~/.local/bin/python3 -m unittest discover -s desktop/tests -v
```

---

## Available MCP Tools (21 Tools)

| Tool | Purpose |
| --- | --- |
| `tv_status` | Check installation, app version, running state, CDP connectivity, and open page targets |
| `tv_launch` | Launch or restart (`restart: true`) TradingView with `--remote-debugging-port=9222 --remote-debugging-address=127.0.0.1` |
| `tv_list_targets` | List all inspectable Electron CDP targets (windows, chart tabs, workers) |
| `tv_get_chart_state` | Read active symbol, timeframe/resolution, title, OHLC/change legend values, multi-pane list, and URL |
| `tv_set_symbol` | Switch active chart ticker (`TradingViewApi` with keyboard symbol-search fallback) |
| `tv_set_timeframe` | Change chart resolution (`1`, `5`, `15`, `60`, `240`, `1D`, `1W`, `1M`) |
| `tv_get_indicators` | List indicators/studies across all panes (`data-qa-id` legend + `TradingViewApi.chart(i).getAllStudies()`) |
| `tv_get_watchlist` | Extract visible watchlist symbols, last prices, and daily changes from the sidebar DOM |
| `tv_list_watchlists` | List all custom and colored watchlists and full ticker arrays via TradingView's session API |
| `tv_create_watchlist` | Create a new custom TradingView watchlist with an array of symbols |
| `tv_get_strategy_metrics` | Read Strategy Tester `reportData()` across all panes (net profit %, win rate %, profit factor, max DD %, trades, buy & hold %) even when the drawer is collapsed |
| `tv_list_saved_scripts` | List all saved user Pine Script indicators & strategies in TradingView cloud (`My scripts`) |
| `tv_save_pine_script` | Compile and create/update a Pine Script directly via `pineEditorApi()`, returning compiler errors and warnings |
| `tv_get_pine_code` | Read code from an open Monaco Pine Editor panel |
| `tv_set_pine_code` | Replace code in an open Monaco Pine Editor panel |
| `tv_get_alerts` | Inspect active and stopped alerts in the Alerts sidebar |
| `tv_watchlist_report` | Scan all unique tickers in `Mag 7 Tech` (7 stocks), compute 6-engine weighted score (`-100%..+100%`), Buy/Sell advice, RSI, ATR%, 200D EMA distance, ATR stop, Trail Exit, Event Risk, 20D support/resistance, and Risk Level (`LOW` / `MODERATE` / `HIGH` / `EXTREME`) |
| `tv_screenshot` | Capture a PNG screenshot of the chart/tab (returned as an MCP `image/png` block and optionally saved to `save_path`) |
| `tv_click_text` | Find and click a visible button, tab, or menu item matching text |
| `tv_press_key` | Dispatch a keyboard key press (`Enter`, `Escape`, `ArrowDown`, etc.) with optional modifiers |
| `tv_evaluate_js` | Evaluate a JavaScript expression inside the TradingView page context via CDP |

Optional environment variables: `TV_CDP_HOST` (loopback only, default `127.0.0.1`), `TV_CDP_PORT` (default `9222`), `TV_CDP_TIMEOUT` (seconds, default `15`; set to `45` for batch cloud compilations).

---

## Magnificent 7 Strategy, Layout & Alert Setup

### Live Workspace in TradingView (`thomashkg`)
- **Saved Layout**: **`Mag 7 Strategies`** (2-pane synced view, `1D` timeframe)
  - **Left Pane**: `Mag 7 #3 - BB RSI Regime (v6)` — clean backtest entries/exits + Strategy Tester metrics.
  - **Right Pane**: `Mag 7 Triple Consensus + Alerts (v6)` — Supertrend + EMA 50/200 + compact bottom-right Consensus Dashboard + state-latched `S-BUY` / `S-SELL` badges.
- **Custom Watchlist**: **`Mag 7 Tech`** (`id: 361819539`) — `NASDAQ:AAPL`, `NASDAQ:MSFT`, `NASDAQ:NVDA`, `NASDAQ:GOOG`, `NASDAQ:AMZN`, `NASDAQ:META`, `NASDAQ:TSLA`. Clicking any stock updates both panes together.
- **Active Technical Alerts (7 of 20 Essential slots used, 13 free)**:
  - 1 unified alert per Mag 7 stock on `1D` using **`Mag 7 Triple Consensus + Alerts (v6)` → `Any alert() function call`**.
  - Fires on **both `STRONG BUY` (≥2/3 engines bullish) and `STRONG SELL` (≤−2/3 engines bearish)** on confirmed bar close (`ULTRA` prefix at `3/3`), with an 8-bar same-direction cooldown and state latch to prevent alert spam.

### Real TradingView Backtest Benchmarks (`1D`, 2020–2026, `0.05%` commission + `1` tick slippage)

| Ticker | `#3 BB + RSI Regime` | `#2 Supertrend Confluence` | `#1 EMA Pullback` | Top Strategy |
| --- | --- | --- | --- | --- |
| **AAPL** | **+61.35%** · PF **2.61** · DD 13.96% · 29t | +59.85% · PF 1.63 · DD 15.61% · 32t | +14.05% · PF 1.19 · DD 30.42% · 37t | `#3 BB+RSI` |
| **MSFT** | **+92.33%** · PF **3.14** · WR 60.7% · DD **8.86%** · 28t | +34.09% · PF 1.49 · DD 18.53% · 31t | +14.66% · PF 1.14 · DD 30.72% · 34t | `#3 BB+RSI` |
| **NVDA** | +114.88% · PF **3.98** · DD **20.89%** · 13t | **+172.81%** · PF 2.64 · DD 36.08% · 19t | +85.08% · PF 1.70 · WR 54.2% · 24t | `#2 ST` (return) / `#3 BB+RSI` (PF/DD) |
| **GOOG** | +14.36% · PF 1.30 · DD 17.22% · 29t | **+103.04%** · PF **2.59** · DD 22.69% · 25t | +45.70% · PF 1.52 · DD 17.09% · 25t | `#2 Supertrend` |
| **AMZN** | +6.55% · PF 1.16 · DD 14.68% · 33t | **+18.40%** · PF **1.35** · DD 20.85% · 26t | −25.08% · PF 0.68 · DD 26.88% · 29t | `#2 Supertrend` |
| **META** | **+67.87%** · PF **1.63** · DD 19.91% · 31t | +40.93% · PF 1.37 · DD 38.44% · 32t | −33.89% · PF 0.52 · DD 36.85% · 22t | `#3 BB+RSI` |
| **TSLA** | **+4.36%** · PF **1.04** · DD 29.99% · 22t | −8.20% · PF 0.93 · DD 39.41% · 22t | −3.62% · PF 0.98 · DD 42.15% · 28t | `#3 BB+RSI` |

### Why This 3-Strategy Combination Balances Return & Risk

Single indicators fail when market regimes shift—a trend indicator gets chopped up in sideways markets, while a dip-buying indicator gets run over in a real breakdown. These three strategies were paired specifically because they measure **different dimensions of price action**:

| Strategy Engine | Market Regime It Excels In | What It Filters Out | Weakness Alone |
| --- | --- | --- | --- |
| **#1 EMA 50/200 + RSI Pullback** | Secular uptrends with orderly 5%–15% dips | Keeps you out of prolonged bear markets (`Close < 200D EMA`) and avoids chasing green candles | Too slow in sharp V-shaped reversals (`AMZN`, `META`, `TSLA` lagged on default params) |
| **#2 Supertrend (10,3) + MACD + RSI** | Strong, sustained momentum breakouts (`NVDA +172.8%`, `GOOG +103.0%`) | Filters out weak bounces by requiring trend flip **and** positive momentum velocity | Larger drawdowns (`22%–39%`) when volatile stocks whip back and forth |
| **#3 Bollinger Bands (20,2) + RSI + Volume** | Both calm range-bound trends (`MSFT`, `AAPL`) and volume-backed expansions (`NVDA`) | Requires **volume confirmation** on breakouts and respects the 200D EMA on dips | Fewer signals during ultra-steady grinds; modest upside capture vs. Buy & Hold |

#### How Combining Them Maximizes Risk-Adjusted Performance
1. **Different Inputs, Fewer False Signals (`2/3+` Consensus):** Requiring **at least 2 of 3 independent engines** to agree (`STRONG BUY` at `≥ +2/3`, `STRONG SELL` at `≤ -2/3`) eliminates most single-indicator headfakes. `3/3` (`ULTRA`) flags rare full alignment across trend, momentum, and volatility.
2. **Asymmetric Winners vs. Controlled Drawdowns:**
   - Across all 7 Mag 7 stocks (`2020–2026`, `1D`, with `0.05%` commission + `1` tick slippage), **`#3 BB + RSI Regime`** was **7/7 profitable** with an average **Profit Factor of `2.12`** and an average **Max Drawdown of only `17.9%`** (vs. `50%–70%` drawdowns experienced by Mag 7 stocks during the 2022 bear market).
   - **`#2 Supertrend Confluence`** was **6/7 profitable** and captured the largest trend waves (`NVDA +172.8%`, `GOOG +103.0%`), lifting total upside when momentum persists.
   - **`#1 EMA Pullback`** acts primarily as a **macro regime gatekeeper** in the consensus score—helping prevent aggressive buys below the 200-day EMA.
3. **Built-In Risk Brakes (Not Just Entry Triggers):**
   - **Volatility-Scaled Stops (`2.5× ATR` trailing stop):** Gives high-beta names (`NVDA`, `TSLA`) room to breathe without getting shaken out by normal noise, while keeping tight dollar risk on calmer stocks (`AAPL`, `MSFT`).
   - **Overbought Cap (`RSI >= 75`):** Downgrades `BUY`/`STRONG BUY` to `HOLD (EXTENDED/OVERBOUGHT)` in the 4x-daily reports so you avoid buying climax tops right before mean-reversion pullbacks.
   - **State Latch + 8-Bar Cooldown + `barstate.isconfirmed`:** Fires alerts only on confirmed daily closes (`4:00 PM ET`), preventing intrabar fakeouts and repeated churn in sideways chop.
4. **Honest Tradeoff vs. Buy & Hold:** No rule-based swing strategy beat raw Buy & Hold cumulative return during the historic 2020–2026 AI bull run. The value of this combination is **staying in high-probability uptrends while stepping aside during deep drawdowns**—trading a slice of peak upside for substantially lower portfolio drawdown and clearer, unemotional exit rules.

---

## 4x-Daily Watchlist Buy/Sell & Risk Report (9am, 12pm, 4pm, 9pm ET)

### Schedule & Delivery
- **Schedule (Weekdays Mon–Fri, `America/New_York`)**:
  - **9:00 AM ET** — Pre-market check (prior daily close baseline + pre-open risk check before 9:30 AM cash open)
  - **12:00 PM ET** — Midday intrabar check (*note: `1D` candle is still forming intrabar*)
  - **4:00 PM ET** — **Market Close check** (*authoritative `1D` bar-close confirmation for swing entries/exits*)
  - **9:00 PM ET** — Evening wrap-up & next-session game plan
- **Stocks Covered**: **`Mag 7 Tech`** watchlist (7 stocks: `AAPL`, `MSFT`, `NVDA`, `GOOG`, `AMZN`, `META`, `TSLA`), sorted from **STRONG BUY** down to **STRONG SELL**.
- **Outputs**:
  - Rolling Antigravity automation thread (`--reuse-conversation`) highlighting **signal upgrades/downgrades, risk-level shifts, and >2% price moves** since the previous check.
  - Dated Markdown archive: `reports/YYYY-MM-DD/HHMM_tech_watchlist_report.md` and `reports/latest_report.md` (git-ignored by default so personal run logs aren't accidentally committed).
- **Manual CLI Run Anytime**:
  ```bash
  ~/.local/bin/python3 desktop/scripts/generate_watchlist_report.py
  ```

### Advice & Quantitative Risk Rubric
- **6-Engine Weighted Score (`-100%` to `+100%`):**
  - **Anchored VWAP + Volume/Turnover:** `25%`
  - **Supertrend + MACD:** `25%`
  - **Relative Strength vs. `QQQ`:** `15%` *(live on Remote)*
  - **BB + RSI Regime:** `15%`
  - **Squeeze / VCP Breakout:** `10%`
  - **EMA Pullback (`50/200`):** `10%`
- **Action Thresholds:**
  - `≥ +80%`: **`STRONG BUY`** (*capped at `HOLD (OVERBOUGHT)` if `RSI(14) >= 75`*)
  - `+60%` to `+79%`: **`BUY`** (*capped at `HOLD (EXTENDED)` if `RSI(14) >= 75`*)
  - `+20%` to `+59%`: **`HOLD / BUY DIPS`**
  - `-19%` to `+19%`: **`HOLD / WAIT`**
  - `-59%` to `-20%`: **`CAUTION / TRIM`**
  - `-79%` to `-60%`: **`SELL`**
  - `≤ -80%`: **`STRONG SELL`**
- **Layer 2 (Earnings Event-Risk Gate):** Flags `EARNINGS SOON (YYYY-MM-DD)` when earnings are within 5 days, else `CLEAR` (enabled on both Remote and Desktop).
- **Layer 3 (Targets & Trailing Exit):** `TP1` (`1.5× ATR`), `TP2` (`3.0× ATR`), `Prevent Loss / Stop` (`2.5× ATR`), and **`Trail Exit`** (higher of `Supertrend` or rising `AVWAP` below price).
- **Risk Level (`LOW` / `MODERATE` / `HIGH` / `EXTREME`)**:
  - Daily volatility `ATR(14) / Price`: `>= 4.5%` (+3), `3.0%–4.49%` (+2), `2.0%–2.99%` (+1), `< 2.0%` (0)
  - Macro trend: `Price < 200D EMA` (+2) or `> +25%` extended above `200D EMA` (+1)
  - Momentum extreme: `RSI(14) >= 75` or `RSI(14) <= 28` (+1)
  - Total points: `0–1` = **`LOW`**, `2–3` = **`MODERATE`**, `4` = **`HIGH`**, `5+` = **`EXTREME`**.
- **Scheduled Report Operational Risks**:
  - **Machine Sleep / App State**: Local macOS cron automations only fire while the Mac is awake and logged in. If TradingView was quit, the report workflow calls `tv_launch` to reopen it with loopback CDP.
  - **Intrabar vs. Confirmed Close**: At **9:00 AM** and **12:00 PM ET**, the current day's `1D` bar is not yet closed—treat midday `BUY`/`SELL` shifts as developing setups and wait for the **4:00 PM ET** daily close to confirm swing signals.

---

## Risks, Limitations & Operational Safeguards

### 1. Financial, Backtest & Market Risks (Not Financial Advice)
- **No Guaranteed Performance**: Past backtest profitability does not guarantee future profits. Every technical strategy experiences losing streaks and drawdowns.
- **Secular Bull-Market & Survivorship Bias**: Testing the "Magnificent 7" over 2020–2026 reflects seven mega-cap winners during an extraordinary AI/cloud bull cycle. While `#3 BB + RSI Regime` (7/7 profitable, avg PF `2.12`, avg max DD `17.9%`) and `#2 Supertrend Confluence` (6/7 profitable) controlled drawdowns well, **none** beat pure Buy & Hold on raw cumulative return over that runaway uptrend, and `#1 EMA Pullback` lost money on `AMZN`, `META`, and `TSLA`.
- **Overnight & Earnings Gap Risk**: Daily (`1D`) strategies confirm signals at bar close and execute on the next open. Mega-cap tech stocks routinely gap 5%–20% overnight on earnings, guidance, or macro news, bypassing ATR stop levels and causing worse fills than modeled by `0.05%` commission and `1` tick slippage. Avoid opening fresh swing positions right before earnings releases.
- **Whipsaw / Choppy Regimes**: Trend-following indicators (`Supertrend`, `MACD`, `EMA`) underperform in sideways, range-bound markets (as seen on `TSLA` `1D` where high volatility chop compressed Profit Factor near `1.0`).
- **Repainting Safeguard**: All 5 scripts enforce `barstate.isconfirmed` before firing alerts or plotting signals so historical markers match real-time bar-close execution. If you modify the scripts to fire intrabar (`alert.freq_once_per_bar`), signals can appear and disappear before the daily close.

### 2. TradingView Plan & Account Constraints (Free & Essential)

#### Running on the TradingView Free (Basic) Plan
Most of this project **works on TradingView Free**:

| Feature | Works on Free? | Free Plan Limit | How to Run It on Free |
| --- | :---: | --- | --- |
| **Python MCP Server (`server.py`)** | **Yes** | No limit | Works identically over local CDP (`127.0.0.1:9222`). |
| **All 7 Pine Script v6 Strategies** | **Yes** | 2 indicators/chart | `Mag 7 Weighted 3-Layer Dashboard (v6)` uses only **1 slot**, leaving 1 slot free. |
| **Real `1D` Strategy Backtests** | **Yes** | Standard bar history | Run one strategy at a time on a single pane. |
| **4x-Daily Buy/Sell & Risk Reports** | **Yes** | No limit | `tv_watchlist_report` scans symbols sequentially on 1 chart — unlimited stocks. |
| **Saved Layouts & Split Panes** | Partial | **1 layout, 1 chart/tab** | Use a single-pane layout instead of a 2-pane split view. |
| **Watchlists** | Partial | **1 custom watchlist** | Combine all tracked tickers into that single list. |
| **Native TradingView Alerts** | **Limited** | Very few active alerts | Cannot hold all 7 Mag 7 native alerts at once — rely on the **4x-daily Python report** instead. |

*(Without a TradingView account at all, the same strategies and reports can be implemented locally in Python using `yfinance` + `pandas`.)*

#### Essential Plan Constraints
- **Alert Expiration (~30 Days)**: On TradingView Essential, technical alerts cannot be open-ended—they expire after roughly 1 month (current batch expires **January 29, 2027**). Once expired, they stop firing silently until renewed in the Alerts sidebar.
- **20 Technical Alert Cap & No Watchlist Alerts**: Watchlist-wide alerts require TradingView Premium. If you switch from unified `alert()` calls (1 alert/stock) to separate buy/sell alerts per strategy (`7 stocks × 3 strategies × 2 = 42`), you will hit the 20-alert cap. Keep unified `Any alert() function call` alerts to stay at 7/20 slots.
- **5 Active Saved Layout Cap**: Essential limits active saved layouts to 5 (plus 2 charts per tab and 5 indicators per chart). Overwriting or deleting a saved layout is irreversible—always export Pine code locally and confirm before replacing any layout.
- **History Window Depth**: TradingView loads a finite bar window on Essential (~5K–10K bars) and lazy-loads deeper history on scroll, which can slightly shift very long-horizon `Buy & Hold` comparisons across chart reloads.

### 3. Technical, Security & CDP Automation Risks
- **Local Debug Port Security (`127.0.0.1:9222`)**: Anyone able to reach the CDP port has full control over the logged-in TradingView Electron session (including cookies, private scripts, alerts, and any connected brokerage panel).
  - `cdp_client.py` explicitly rejects non-loopback hosts (`127.0.0.1`, `localhost`, `::1` only).
  - `launch_tradingview.sh` and `tv_launch` always bind `--remote-debugging-address=127.0.0.1`. **Never** expose port `9222` to `0.0.0.0` or untrusted local processes, and disconnect live brokerage accounts when testing automation scripts.
- **TradingView Desktop Auto-Updates**: TradingView Desktop updates automatically in the background (e.g., `2.14.0` → `4.0.0` during setup) and uses undocumented internal APIs (`window.TradingViewApi`, `pineEditorApi()`, `reportData()`) and obfuscated CSS classes. Minor updates can break DOM selectors; use `tv_screenshot` and `tv_evaluate_js` to inspect and update selectors when needed.
- **UI Modal & Coordinate Collisions**:
  - In TradingView 4.0.0, clicking **Create alert** opens an **AI alerts BETA** popover before `Create manually`.
  - When automating dropdown clicks inside modals, always exclude `[class*="widgetbar-pages"]` (right sidebar) and assert the modal state before clicking `Create` so clicks never hit background sidebar items or fall back to default `Price Crossing` alerts.
  - Toggling **Bar Replay** injects a temporary `"Unnamed Study"` and shifts chart vertical coordinates; exit Bar Replay when finished.
