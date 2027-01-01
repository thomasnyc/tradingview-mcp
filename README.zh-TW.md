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

## 運作流程圖

### Remote 版流程（預設，唔使 TradingView）
```mermaid
flowchart LR
    T["Mon-Fri 排程<br/>9am / 12pm / 4pm / 9pm ET"] --> WL["讀取清單<br/>remote/watchlists.json"]
    WL --> YF["免費盤中數據<br/>yfinance (15m)"]
    YF --> ENG["3 層加權策略<br/>6 引擎 + 財報門檻 + Trail Exit"]
    ENG --> CH["繪製深色 K 線圖<br/>remote/chart_renderer.py"]
    CH --> OUT["推送報告 + 圖表去 Antigravity<br/>（手機隨時睇）"]
```

### Desktop 版流程（可選，本機 TradingView Desktop）
```mermaid
flowchart LR
    TV["TradingView Desktop<br/>127.0.0.1:9222"] --> MCP["Python MCP Server<br/>desktop/server.py (21 工具)"]
    MCP --> PINE["編譯並儲存<br/>7 支 Pine Script v6"]
    MCP --> SCAN["掃描圖表即時 Bar<br/>watchlist_scanner.js"]
    SCAN --> OUT["雙視窗儀表板 + Alerts<br/>+ reports/latest_report.md"]
```

---

## Desktop 版 vs. Remote 版比較

| 功能 | `desktop/`（本機 TradingView） | `remote/`（雲端 / 手機） |
| :--- | :---: | :---: |
| **唔使開電腦？** | 否（要開 Mac） | **係**（喺遠端主機自動行） |
| **要 TradingView 帳戶？** | 要（Free / Essential） | **唔使**（用免費 `yfinance`） |
| **真實 Strategy Tester 回測** | **有**（2020–2026 真實數據） | 冇（只做即時訊號同圖表） |
| **即時圖表截圖 / Watchlist 同步** | **有**（21 個 `tv_*` 工具） | 冇 |
| **深色 K 線圖表** | 喺 TradingView App 入面睇 | **有**（自動輸出 PNG） |
| **3 層加權策略（含財報提示 + Trail Exit）** | **有** | **有** |
| **Python 額外套件** | 零（純 stdlib） | `yfinance`, `pandas`, `matplotlib` |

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

- **`≥ +80%`**：**STRONG BUY**（強力買入；若 `RSI ≥ 75` 降為 `HOLD (OVERBOUGHT)`）
- **`+60% ～ +79%`**：**BUY**（買入；若 `RSI ≥ 75` 降為 `HOLD (EXTENDED)`）
- **`+20% ～ +59%`**：**HOLD / BUY DIPS**（觀望 / 等回調）
- **`-19% ～ +19%`**：**HOLD / WAIT**（中性觀望）
- **`-59% ～ -20%`**：**CAUTION / TRIM**（小心 / 減倉）
- **`-79% ～ -60%`**：**SELL**（賣出）
- **`≤ -80%`**：**STRONG SELL**（強力賣出）

### 第二層：財報事件風險提示（唔計入分數）
- **Remote 同 Desktop 兩個版本都有**：自動 check 未來 **5 日內**有冇財報，有就標示 `EARNINGS SOON (YYYY-MM-DD)`，冇就寫 `CLEAR`。

### 第三層：止賺、止蝕同移動止賺
- **TP1**：`入場價 + 1.5 × ATR`（建議先袋一部分利潤）
- **TP2**：`入場價 + 3.0 × ATR`
- **Prevent Loss / Stop**：`入場價 − 2.5 × ATR`
- **Trail Exit（移動止賺）**：攞 **Supertrend** 同 **Anchored VWAP** 入面較高但低過現價嗰條線，等強勢股有機會食大啲浪。

### 風險等級評分（`LOW` / `MODERATE` / `HIGH` / `EXTREME`）
- **波動率（ATR / 股價）**：日線 `≥ 4.5%` (+3)、`3.0%–4.49%` (+2)、`2.0%–2.99%` (+1)
- **大趨勢位置**：低過 `200D EMA` (+2)；高過 `200D EMA` 超過 `25%` (+1)
- **極端 RSI**：`RSI ≥ 75` 或 `≤ 28` (+1)
- **總分**：`0–1` = **`LOW`**、`2–3` = **`MODERATE`**、`4` = **`HIGH`**、`5+` = **`EXTREME`**

---

## TradingView 真實回測成績（`1D`, 2020–2026）
*(計入 `0.05%` 手續費 + `1` tick 滑價)*

| 股票 | `#3 BB + RSI Regime` | `#2 Supertrend Confluence` | `#1 EMA Pullback` | 最佳策略 |
| --- | --- | --- | --- | --- |
| **AAPL** | **+61.35%** · PF **2.61** · DD 13.96% | +59.85% · PF 1.63 · DD 15.61% | +14.05% · PF 1.19 · DD 30.42% | `#3 BB+RSI` |
| **MSFT** | **+92.33%** · PF **3.14** · DD **8.86%** | +34.09% · PF 1.49 · DD 18.53% | +14.66% · PF 1.14 · DD 30.72% | `#3 BB+RSI` |
| **NVDA** | +114.88% · PF **3.98** · DD **20.89%** | **+172.81%** · PF 2.64 · DD 36.08% | +85.08% · PF 1.70 | `#2 ST` / `#3 BB+RSI` |
| **GOOG** | +14.36% · PF 1.30 · DD 17.22% | **+103.04%** · PF **2.59** · DD 22.69% | +45.70% · PF 1.52 · DD 17.09% | `#2 Supertrend` |
| **AMZN** | +6.55% · PF 1.16 · DD 14.68% | **+18.40%** · PF **1.35** · DD 20.85% | −25.08% · PF 0.68 · DD 26.88% | `#2 Supertrend` |
| **META** | **+67.87%** · PF **1.63** · DD 19.91% | +40.93% · PF 1.37 · DD 38.44% | −33.89% · PF 0.52 · DD 36.85% | `#3 BB+RSI` |
| **TSLA** | **+4.36%** · PF **1.04** · DD 29.99% | −8.20% · PF 0.93 · DD 39.41% | −3.62% · PF 0.98 · DD 42.15% | `#3 BB+RSI` |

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

## 每日 4 次報告時間（美東時間 ET）

- **9:00 AM ET**：開市前檢查（參考上日收市基準）
- **12:00 PM ET**：午盤檢查（留意：日線未收市）
- **4:00 PM ET**：**收市確認**（最準確嘅 `1D` 訊號確認時間）
- **9:00 PM ET**：晚間總結同第二日部署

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
~/.local/bin/python3 -m unittest discover -s desktop/tests -v
~/.local/bin/python3 desktop/scripts/generate_watchlist_report.py
```
**加 Pine Script 步驟：**
1. 全部 7 支 Pine Script v6 喺 `desktop/pine/`。
2. 開 **TradingView Desktop** → **Pine Editor** → 貼上 [`desktop/pine/mag7_07_weighted_3layer_dashboard.pine`](./desktop/pine/mag7_07_weighted_3layer_dashboard.pine) → 撳 **Save** → **Add to chart**（或者直接叫 Antigravity 幫你搞掂）。

**註冊到 Antigravity (`~/.gemini/config/mcp_config.json`)：**
```json
{
  "mcpServers": {
    "tradingview-desktop": {
      "command": "~/.local/bin/python3",
      "args": ["<PATH_TO_REPO>/desktop/server.py"],
      "env": {
        "TV_CDP_HOST": "127.0.0.1",
        "TV_CDP_PORT": "9222"
      }
    }
  }
}
```

---

## 常用 MCP 工具（共 21 個）
- **狀態與圖表：** `tv_status`、`tv_launch`、`tv_list_targets`、`tv_get_chart_state`、`tv_set_symbol`、`tv_set_timeframe`、`tv_screenshot`
- **策略與回測：** `tv_get_indicators`、`tv_get_strategy_metrics`、`tv_list_saved_scripts`、`tv_save_pine_script`、`tv_get_pine_code`、`tv_set_pine_code`
- **觀察清單與報告：** `tv_get_watchlist`、`tv_list_watchlists`、`tv_create_watchlist`、`tv_get_alerts`、`tv_watchlist_report`
- **進階操控：** `tv_click_text`、`tv_press_key`、`tv_evaluate_js`

---

## TradingView 免費版 (Free) 同安全提醒
- **Free 帳戶可以用到：** Python MCP Server、全部 7 支 Pine Script v6、單視窗 `1D` 回測、同埋每日 4 次報告。
- **Free 帳戶限制：** 只得 1 個 Layout、1 個 Watchlist、每張圖最多 2 個指標（`Mag 7 Weighted 3-Layer Dashboard (v6)` 只佔 1 個位！），Native Alerts 數量非常有限（建議主要睇 Python 報告）。
- **本機除錯 Port 安全：** `127.0.0.1:9222` 只會綁定本機迴圈，**絕對唔好**開放去 `0.0.0.0` 或者外部網絡。

---

## 授權與免責聲明

- **授權**：Apache License 2.0（`Copyright 2026 thomasnyc`）
- **免責聲明**：呢個工具純粹係自動化技術分析，唔係投資建議。歷史回測唔代表未來表現，亦防唔到盤後或者財報跳空風險。
