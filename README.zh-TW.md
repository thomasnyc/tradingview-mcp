> [English](./README.md) | **廣東話 / 繁體中文**

# TradingView Desktop MCP Server 同 Mag 7 策略工具

> **唔使識寫 Code：** 你直接用廣東話或者英文叫 **Antigravity** 幫你跑報告、睇圖、更新設定就得，完全**唔需要**自己開 Code 改。

呢個係一個**唔使裝額外套件嘅 Python 3.12 MCP 伺服器**加**雲端報告工具**，專門幫你睇實 **`Mag 7 Tech`** 科技七巨頭（`AAPL`、`MSFT`、`NVDA`、`GOOG`、`AMZN`、`META`、`TSLA`），用**三層加權共識策略**，每日 4 個時間（**美東時間 9am、12pm、4pm、9pm**）幫你出份清清楚楚嘅**買賣建議、訊號時間、止賺 / 止蝕 / 移動止賺同風險等級**報告。

---

## 兩種用法

1. **`remote/`（預設 — 手機隨時睇，唔使開 TradingView）**
   - 用免費 Yahoo Finance（`yfinance`）攞盤中資料（預設 `15m`），自動出 Buy/Sell 同風險報告，仲會畫埋深色 K 線圖（`reports/charts/<TICKER>.png`）。
   - 直接推送到同一個 Antigravity 對話，用手機 App 就睇到。
2. **`desktop/`（可選 — 本機 macOS TradingView Desktop）**
   - 經安全本機 port（`127.0.0.1:9222`）連去你部 Mac 嘅 **TradingView Desktop**，支援 21 個 `tv_*` MCP 工具、7 支 Pine Script v6 策略同真實回測。

> **安全規則：** [AGENTS.md](./AGENTS.md) 同 `.agents/rules/protect-existing-state.md` 寫明唔畀 Agent 或者 MCP 未經你確認就改或者刪任何原有設定、Profile、Layout、Watchlist、Alert 或者 Script。

---

## 三層加權策略架構（`-100%` 到 `+100%`）

### 第一層：6 個引擎加權分數
| 引擎 | 作用 | 權重 |
| :--- | :--- | :---: |
| **Anchored VWAP + 成交量 / 成交額** | 睇大戶防守位同有冇量支持 | **25%** |
| **Supertrend + MACD** | 大趨勢方向過濾 | **25%** |
| **相對強弱 vs. `QQQ`** | 揀跑贏大市嘅龍頭股（Remote 即時攞數據） | **15%** |
| **BB + RSI Regime** | 波動同回調位確認 | **15%** |
| **Squeeze / VCP 突破** | 橫行壓縮後突破時機 | **10%** |
| **EMA Pullback (`50/200`)** | 均線回調確認 | **10%** |

- **`≥ +80%`**：**STRONG BUY**（強力買入）
- **`≥ +60%`**：**BUY**（買入）
- **`-59% ～ +59%`**：**HOLD / CAUTION**（觀望 / 小心）
- **`≤ -60%`**：**SELL**（賣出）
- **`≤ -80%`**：**STRONG SELL**（強力賣出）

### 第二層：財報事件風險提示（唔計入分數）
- **Remote 同 Desktop 兩個版本都有**：會自動 check 未來 **5 日內**有冇財報，有就標示 `EARNINGS SOON (YYYY-MM-DD)`，冇就寫 `CLEAR`。

### 第三層：止賺、止蝕同移動止賺
- **TP1**：`入場價 + 1.5 × ATR`（建議先袋一部分利潤）
- **TP2**：`入場價 + 3.0 × ATR`
- **Prevent Loss / Stop**：`入場價 − 2.5 × ATR`
- **Trail Exit（移動止賺）**：攞 **Supertrend** 同 **Anchored VWAP** 入面較高但低過現價嗰條線，等強勢股有機會食大啲浪。

---

## TradingView Desktop 雙視窗設定同點睇

1. **將單一整合儀表板加入 My scripts**
   - 開 **TradingView Desktop** → **Pine Editor** → 貼上 [`desktop/pine/mag7_07_weighted_3layer_dashboard.pine`](./desktop/pine/mag7_07_weighted_3layer_dashboard.pine) → 撳 **Save** → **Add to chart**（亦可以直接叫 Antigravity 幫你存入 **My scripts**）。
   - 全部 7 支 `.pine` 腳本都放喺 `desktop/pine/`（`mag7_01` 到 `mag7_07`）。
2. **建議嘅雙視窗（`1D`）擺法**
   - **左邊視窗 (`1D` — `Mag 7 Weighted 3-Layer Dashboard (v6)`)**：睇總分、`EMA 50/200`、**Anchored VWAP**、**Supertrend**、`BUY`/`SELL` 標籤同右上角 11 行表（一次過睇晒 6 個引擎同 `TP1`/`TP2`/`Stop`/`Trail Exit`）。
   - **右邊視窗 (`1D` — `Mag 7 #3 - BB RSI Regime (v6)`)**：做二次確認，睇吓係咪靚嘅回調位，唔好亂追高。
3. **每日 30 秒睇盤流程**
   - 喺右邊 **`Mag 7 Tech`** watchlist 逐隻撳落去，左右兩個圖會同步轉。左邊出 `BUY` / `STRONG BUY` 而右邊又確認回調企穩，信心就最高。

---

## 快速安裝

### 方案 A：Remote 版（唔使開 TradingView）
```bash
git clone https://github.com/thomasnyc/tradingview-mcp.git
cd tradingview-mcp
uv run --with yfinance --with pandas --with matplotlib python3 remote/free_market_report.py
```

### 方案 B：Desktop 版（macOS + TradingView Desktop）
```bash
git clone https://github.com/thomasnyc/tradingview-mcp.git
cd tradingview-mcp
./desktop/launch_tradingview.sh --restart
python3 -m unittest discover -s desktop/tests -v
python3 desktop/scripts/generate_watchlist_report.py
```
**加 Pine Script 步驟：**
1. 全部 7 支 Pine Script v6 喺 `desktop/pine/`。
2. 開 **TradingView Desktop** → **Pine Editor** → 貼上 [`desktop/pine/mag7_07_weighted_3layer_dashboard.pine`](./desktop/pine/mag7_07_weighted_3layer_dashboard.pine) → 撳 **Save** → **Add to chart**（或者直接叫 Antigravity 幫你搞掂）。

---

## 授權同免責聲明

- **授權**：Apache License 2.0（`Copyright 2026 thomasnyc`）
- **免責聲明**：呢個工具純粹係自動化技術分析，唔係投資建議。任何訊號同價位都唔保證賺錢，亦防唔到盤後或者財報跳空風險。
