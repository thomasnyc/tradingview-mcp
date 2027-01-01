> [English](./README.md) | **繁體中文**

# TradingView Desktop MCP Server 與 Mag 7 策略套件

> **完全不需寫程式：** 你可以直接用白話文請 **Antigravity** 幫你執行、檢查、更新與產生所有報告及 TradingView 設定，完全**不需要**自己打開或修改程式碼。

這是一個**零外部依賴的 Python 3.12 MCP 伺服器**與**雲端報告工具**，專門追蹤 **`Mag 7 Tech`** 科技七巨頭（`AAPL`、`MSFT`、`NVDA`、`GOOG`、`AMZN`、`META`、`TSLA`），採用**三層加權共識策略**，並於每個交易日固定時間（**美東時間 9am、12pm、4pm、9pm**）產生清楚的**買賣建議、訊號時間、停利 / 止損 / 移動止盈與風險等級**報告。

---

## 兩種執行模式

1. **`remote/`（預設 — 適合手機遠端查看，無需 TradingView）**
   - 透過免費的 Yahoo Finance（`yfinance`）取得盤中資料（預設 `15m`），產生 Buy/Sell 與風險報告及深色 K 線圖（`reports/charts/<TICKER>.png`）。
   - 直接推送到同一個滾動式 Antigravity 對話，方便在手機 App 上檢視。
2. **`desktop/`（選用 — 本機 macOS TradingView Desktop）**
   - 透過安全的本機迴圈埠（`127.0.0.1:9222`）連線至 **TradingView Desktop**，支援 21 個 `tv_*` MCP 工具、7 支 Pine Script v6 策略與即時回測。

> **安全保護規則：** [AGENTS.md](./AGENTS.md) 與 `.agents/rules/protect-existing-state.md` 明確禁止代理程式或 MCP 伺服器在未經確認的情況下修改或刪除任何既有設定、個人資料、版面配置、觀察清單、快訊或腳本。

---

## 三層加權策略架構（`-100%` 至 `+100%`）

### 第一層：6 引擎加權進場分數
| 引擎 | 角色 | 權重 |
| :--- | :--- | :---: |
| **Anchored VWAP + 成交量 / 成交額** | 機構防守價位與量能確認 | **25%** |
| **Supertrend + MACD** | 主要趨勢方向過濾 | **25%** |
| **相對強弱 vs. `QQQ`** | 強勢龍頭股篩選（Remote 即時抓取） | **15%** |
| **BB + RSI Regime** | 波動與回調均值回歸 | **15%** |
| **Squeeze / VCP 突破** | 波動壓縮後突破時機 | **10%** |
| **EMA Pullback (`50/200`)** | 均線回調確認 | **10%** |

- **`≥ +80%`**：**STRONG BUY**（強力買進）
- **`≥ +60%`**：**BUY**（買進）
- **`-59% ～ +59%`**：**HOLD / CAUTION**（觀望 / 謹慎）
- **`≤ -60%`**：**SELL**（賣出）
- **`≤ -80%`**：**STRONG SELL**（強力賣出）

### 第二層：財報事件風險門檻（修飾因子）
- **Remote 與 Desktop 兩版本皆已支援**：檢查未來 **5 天內**是否有財報，並標示 `EARNINGS SOON (YYYY-MM-DD)` 或 `CLEAR`。

### 第三層：停利、止損與移動止盈
- **TP1**：`進場價 + 1.5 × ATR`（建議先鎖定部分獲利）
- **TP2**：`進場價 + 3.0 × ATR`
- **Prevent Loss / Stop**：`進場價 − 2.5 × ATR`
- **Trail Exit（移動止盈）**：取 **Supertrend** 與 **Anchored VWAP** 較高且低於現價者，讓強勢趨勢有機會延續至更高報酬比。

---

## TradingView Desktop 雙視窗設定與使用方式

1. **將單一整合儀表板加入 My scripts**
   - 開啟 **TradingView Desktop** → **Pine Editor** → 貼上 [`desktop/pine/mag7_07_weighted_3layer_dashboard.pine`](./desktop/pine/mag7_07_weighted_3layer_dashboard.pine) → 點選 **Save**。
2. **建議的雙視窗（`1D`）配置**
   - **左視窗 (`1D` — `Mag 7 Weighted 3-Layer Dashboard (v6)`)**：顯示加權總分、`EMA 50/200`、**Anchored VWAP**、**Supertrend**、`BUY`/`SELL` 標籤與右上角 11 列儀表板（含 6 個引擎狀態與 `TP1`/`TP2`/`Stop`/`Trail Exit`）。
   - **右視窗 (`1D` — `Mag 7 #3 - BB RSI Regime (v6)`)**：作為二次確認工具，確認是否處於健康回調位置，避免追高。
3. **每日 30 秒檢查流程**
   - 依序點選右側 **`Mag 7 Tech`** 觀察清單中的 7 檔股票，兩側視窗會同步切換。當左視窗發出 `BUY` / `STRONG BUY` 且右視窗同步確認時，訊號可信度最高。

---

## 快速安裝

### 選項 A：Remote 版本（無需 TradingView）
```bash
git clone https://github.com/thomasnyc/tradingview-mcp.git
cd tradingview-mcp
uv run --with yfinance --with pandas --with matplotlib python3 remote/free_market_report.py
```

### 選項 B：Desktop 版本（macOS + TradingView Desktop）
```bash
git clone https://github.com/thomasnyc/tradingview-mcp.git
cd tradingview-mcp
./desktop/launch_tradingview.sh --restart
python3 -m unittest discover -s desktop/tests -v
python3 desktop/scripts/generate_watchlist_report.py
```
**Pine Script 安裝步驟：**
1. 所有 7 支 Pine Script v6 檔案皆位於 `desktop/pine/`（`mag7_01` ～ `mag7_07`）。
2. 開啟 **TradingView Desktop** → **Pine Editor** → 貼上 [`desktop/pine/mag7_07_weighted_3layer_dashboard.pine`](./desktop/pine/mag7_07_weighted_3layer_dashboard.pine) → 點選 **Save** → **Add to chart**（也可以直接請 Antigravity 幫你存入 **My scripts**）。

---

## 授權與風險免責聲明

- **授權條款**：Apache License 2.0（`Copyright 2026 thomasnyc`）
- **免責聲明**：本專案僅提供自動化技術分析工具，不構成任何投資建議。所有訊號與價位均不保證未來獲利，亦無法防範盤後或財報跳空風險。
