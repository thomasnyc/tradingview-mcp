---
description: Safety rule prohibiting the agent or MCP server from updating or deleting any existing settings, profile, layouts, scripts, alerts, watchlists, or chats.
---

# Mandatory Protection Rule: Do Not Modify or Delete Existing State

This rule applies strictly to **every AI agent, automation, and MCP tool (`tradingview-desktop`)** operating in this repository.

## 1. Prohibited Actions (Strictly Forbidden)

The agent and MCP server **MUST NOT** update, overwrite, reset, or delete any of the following **pre-existing** items without a separate, explicit, item-by-item user confirmation:

### A. User Profile & Account Settings
- TradingView account profile, username, email, password, 2FA, billing, subscription, or notification preferences.
- Connected brokerage accounts, paper/live trading account settings, or order execution preferences.
- Never place, modify, or cancel live brokerage orders.

### B. Existing TradingView Data & Assets
- Existing **saved chart layouts** (never rename, overwrite, or call `removeChartFromServer`).
- Existing **watchlists** (never rename, clear, remove symbols from, or delete pre-existing watchlists).
- Existing **alerts** (never pause, edit, or delete pre-existing alerts).
- Existing **Pine Scripts** in **My scripts** (never call `deleteScript` or `saveExistingScript` on scripts not created in the current task).
- Never send HTTP `PUT`, `PATCH`, or `DELETE` requests to TradingView account, profile, settings, chat, or social endpoints via `tv_evaluate_js`.

### C. Existing Chats & Conversations
- Never read, edit, rename, archive, clear, or delete existing **TradingView chats / messages / community posts**.
- Never edit, rename, archive, clear, or delete existing **Antigravity conversations / chats** or transcripts.

### D. Existing Machine & Antigravity Settings
- Never delete or overwrite unrelated entries in `~/.gemini/config/mcp_config.json`, `~/.gemini/config/skills.json`, or other sidecar configs.
- Never modify `~/.gemini/config/config.json` or enable/disable automations programmatically.
- Never alter system shell settings beyond explicit user-requested PATH additions.

## 2. Allowed Operations
- **Read-only inspection**: `tv_status`, `tv_list_targets`, `tv_get_chart_state`, `tv_get_indicators`, `tv_get_watchlist`, `tv_list_watchlists`, `tv_get_strategy_metrics`, `tv_list_saved_scripts`, `tv_get_alerts`, `tv_screenshot`, and `tv_watchlist_report`.
- **Additive creation**: Creating *new* watchlists (`tv_create_watchlist`), *new* Pine scripts, *new* Markdown reports under `reports/`, or *new* files in this repository.
- **Temporary non-destructive chart switching**: Switching ticker/timeframe for analysis only when restoring the user's original symbol and timeframe afterward.

## 3. Enforcement Checklist for `tv_evaluate_js` & MCP Tools
Before running any `tv_evaluate_js` expression or mutation tool:
1. Verify it does **not** touch profile, account settings, billing, brokerage, or chat endpoints/DOM.
2. Verify it does **not** delete, overwrite, or mutate any existing user layout, watchlist, alert, script, or chat.
3. If an action could overwrite or delete something that already exists, **STOP and ask the user first**, naming the exact item to be changed.
