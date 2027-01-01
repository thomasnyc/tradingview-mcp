"""All 21 TradingView Desktop MCP tool definitions and handlers."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .cdp_client import CDPClient, CDPError
from .mcp_server import ToolError

DEFAULT_APP_PATH = "/Applications/TradingView.app"
DEFAULT_BINARY = "/Applications/TradingView.app/Contents/MacOS/TradingView"

KEY_DEFINITIONS: dict[str, dict[str, Any]] = {
    "enter": {"key": "Enter", "code": "Enter", "key_code": 13, "text": "\r"},
    "return": {"key": "Enter", "code": "Enter", "key_code": 13, "text": "\r"},
    "escape": {"key": "Escape", "code": "Escape", "key_code": 27},
    "esc": {"key": "Escape", "code": "Escape", "key_code": 27},
    "tab": {"key": "Tab", "code": "Tab", "key_code": 9},
    "space": {"key": " ", "code": "Space", "key_code": 32, "text": " "},
    "backspace": {"key": "Backspace", "code": "Backspace", "key_code": 8},
    "delete": {"key": "Delete", "code": "Delete", "key_code": 46},
    "arrowup": {"key": "ArrowUp", "code": "ArrowUp", "key_code": 38},
    "arrowdown": {"key": "ArrowDown", "code": "ArrowDown", "key_code": 40},
    "arrowleft": {"key": "ArrowLeft", "code": "ArrowLeft", "key_code": 37},
    "arrowright": {"key": "ArrowRight", "code": "ArrowRight", "key_code": 39},
    "home": {"key": "Home", "code": "Home", "key_code": 36},
    "end": {"key": "End", "code": "End", "key_code": 35},
}


class TradingViewTools:
    """Implements all TradingView Desktop MCP tools on top of CDPClient."""

    def __init__(
        self,
        cdp_client: CDPClient | None = None,
        app_path: str = DEFAULT_APP_PATH,
        binary_path: str = DEFAULT_BINARY,
    ) -> None:
        self.cdp = cdp_client or CDPClient()
        self.app_path = app_path
        self.binary_path = binary_path
        self._repo_root = Path(__file__).resolve().parent.parent

    def definitions(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "tv_status",
                "description": (
                    "Check whether TradingView Desktop is installed, running, and exposing "
                    "the Chrome DevTools Protocol (CDP) debug port."
                ),
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
                "handler": self.tv_status,
            },
            {
                "name": "tv_launch",
                "description": (
                    "Launch TradingView Desktop with --remote-debugging-port bound strictly to "
                    "127.0.0.1. Set restart=true to gracefully quit an existing instance first."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "restart": {"type": "boolean", "description": "Quit running TradingView first."},
                        "wait_seconds": {"type": "integer", "description": "Wait timeout in seconds (default 15)."},
                    },
                    "additionalProperties": False,
                },
                "handler": self.tv_launch,
            },
            {
                "name": "tv_list_targets",
                "description": "List all inspectable TradingView Electron CDP targets.",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
                "handler": self.tv_list_targets,
            },
            {
                "name": "tv_get_chart_state",
                "description": "Read active symbol, timeframe, legend OHLC values, panes, and URL.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"target_id": {"type": "string"}},
                    "additionalProperties": False,
                },
                "handler": self.tv_get_chart_state,
            },
            {
                "name": "tv_set_symbol",
                "description": "Switch the active chart ticker/symbol.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "symbol": {"type": "string"},
                        "target_id": {"type": "string"},
                    },
                    "required": ["symbol"],
                    "additionalProperties": False,
                },
                "handler": self.tv_set_symbol,
            },
            {
                "name": "tv_set_timeframe",
                "description": "Change the active chart timeframe/resolution (e.g. '15', '60', '1D', '1W').",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "timeframe": {"type": "string"},
                        "target_id": {"type": "string"},
                    },
                    "required": ["timeframe"],
                    "additionalProperties": False,
                },
                "handler": self.tv_set_timeframe,
            },
            {
                "name": "tv_get_indicators",
                "description": "List indicators/studies currently displayed across all panes.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"target_id": {"type": "string"}},
                    "additionalProperties": False,
                },
                "handler": self.tv_get_indicators,
            },
            {
                "name": "tv_get_watchlist",
                "description": "Extract visible watchlist symbols, last prices, and changes from the sidebar DOM.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"target_id": {"type": "string"}},
                    "additionalProperties": False,
                },
                "handler": self.tv_get_watchlist,
            },
            {
                "name": "tv_get_strategy_metrics",
                "description": "Read Strategy Tester reportData across all panes (with DOM fallback).",
                "inputSchema": {
                    "type": "object",
                    "properties": {"target_id": {"type": "string"}},
                    "additionalProperties": False,
                },
                "handler": self.tv_get_strategy_metrics,
            },
            {
                "name": "tv_get_pine_code",
                "description": "Read current source code from the open Pine Script editor.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"target_id": {"type": "string"}},
                    "additionalProperties": False,
                },
                "handler": self.tv_get_pine_code,
            },
            {
                "name": "tv_set_pine_code",
                "description": "Replace source code inside the open Monaco Pine Script editor.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string"},
                        "target_id": {"type": "string"},
                    },
                    "required": ["code"],
                    "additionalProperties": False,
                },
                "handler": self.tv_set_pine_code,
            },
            {
                "name": "tv_screenshot",
                "description": "Capture a PNG screenshot of the active TradingView chart/tab via CDP.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "target_id": {"type": "string"},
                        "save_path": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
                "handler": self.tv_screenshot,
            },
            {
                "name": "tv_click_text",
                "description": "Find and click a visible button, tab, or menu item matching text.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "exact": {"type": "boolean"},
                        "target_id": {"type": "string"},
                    },
                    "required": ["text"],
                    "additionalProperties": False,
                },
                "handler": self.tv_click_text,
            },
            {
                "name": "tv_press_key",
                "description": "Send a keyboard key press with optional modifiers.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "key": {"type": "string"},
                        "modifiers": {
                            "type": "array",
                            "items": {"type": "string", "enum": ["alt", "ctrl", "meta", "shift"]},
                        },
                        "target_id": {"type": "string"},
                    },
                    "required": ["key"],
                    "additionalProperties": False,
                },
                "handler": self.tv_press_key,
            },
            {
                "name": "tv_evaluate_js",
                "description": "Evaluate a JavaScript expression inside the active TradingView tab via CDP.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "expression": {"type": "string"},
                        "target_id": {"type": "string"},
                    },
                    "required": ["expression"],
                    "additionalProperties": False,
                },
                "handler": self.tv_evaluate_js,
            },
            {
                "name": "tv_list_saved_scripts",
                "description": "List saved user Pine Script indicators and strategies via pineEditorApi.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"target_id": {"type": "string"}},
                    "additionalProperties": False,
                },
                "handler": self.tv_list_saved_scripts,
            },
            {
                "name": "tv_save_pine_script",
                "description": "Compile and save (create or update) a Pine Script via pineEditorApi.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "code": {"type": "string"},
                        "script_id": {"type": "string"},
                        "target_id": {"type": "string"},
                    },
                    "required": ["name", "code"],
                    "additionalProperties": False,
                },
                "handler": self.tv_save_pine_script,
            },
            {
                "name": "tv_list_watchlists",
                "description": "List all custom and colored watchlists with their symbol arrays.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"target_id": {"type": "string"}},
                    "additionalProperties": False,
                },
                "handler": self.tv_list_watchlists,
            },
            {
                "name": "tv_create_watchlist",
                "description": "Create a new custom TradingView watchlist.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "symbols": {"type": "array", "items": {"type": "string"}},
                        "target_id": {"type": "string"},
                    },
                    "required": ["name", "symbols"],
                    "additionalProperties": False,
                },
                "handler": self.tv_create_watchlist,
            },
            {
                "name": "tv_get_alerts",
                "description": "Inspect active and stopped alerts in the Alerts sidebar.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"target_id": {"type": "string"}},
                    "additionalProperties": False,
                },
                "handler": self.tv_get_alerts,
            },
            {
                "name": "tv_watchlist_report",
                "description": (
                    "Scan unique stocks across watchlists (default: ['Mag 7 Tech', 'Tech']), "
                    "compute 3-strategy consensus Buy/Sell advice, ATR%, RSI(14), 200D EMA distance, "
                    "suggested ATR stop, 20D support/resistance, and Risk Level."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "watchlists": {"type": "array", "items": {"type": "string"}},
                        "symbols": {"type": "array", "items": {"type": "string"}},
                        "target_id": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
                "handler": self.tv_watchlist_report,
            },
        ]

    def tv_status(self, _args: dict[str, Any]) -> dict[str, Any]:
        installed = os.path.exists(self.app_path)
        status: dict[str, Any] = {
            "installed": installed,
            "app_path": self.app_path,
            "app_version": self._read_app_version() if installed else None,
            "running": self._tradingview_running(),
            "cdp_url": self.cdp.base_url,
            "cdp_connected": False,
        }
        try:
            ver = self.cdp.version()
            targets = self.cdp.list_targets()
            status["cdp_connected"] = True
            status["browser"] = ver.get("Browser")
            status["protocol_version"] = ver.get("Protocol-Version")
            status["target_count"] = len(targets)
            status["page_targets"] = [
                {"id": t.get("id"), "title": t.get("title"), "url": t.get("url")}
                for t in targets
                if t.get("type") == "page"
            ]
        except CDPError as exc:
            status["cdp_error"] = str(exc)
            status["launch_command"] = (
                f"{self.binary_path} --remote-debugging-port={self.cdp.port} "
                "--remote-debugging-address=127.0.0.1"
            )
        return status

    def tv_launch(self, args: dict[str, Any]) -> dict[str, Any]:
        if not os.access(self.binary_path, os.X_OK):
            raise ToolError(f"TradingView binary not found or not executable at {self.binary_path}.")

        restart = args.get("restart") is True
        wait_seconds = args.get("wait_seconds") if isinstance(args.get("wait_seconds"), int) else 15
        if not (1 <= wait_seconds <= 60):
            wait_seconds = 15

        if self.cdp.reachable() and not restart:
            return {
                "status": "already_connected",
                "cdp_url": self.cdp.base_url,
                "message": f"TradingView is already running with CDP active on {self.cdp.base_url}.",
            }

        if restart and self._tradingview_running():
            subprocess.run(
                ["osascript", "-e", 'tell application "TradingView" to quit'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            deadline = time.time() + 8
            while self._tradingview_running() and time.time() < deadline:
                time.sleep(0.5)

        proc = subprocess.Popen(
            [
                self.binary_path,
                f"--remote-debugging-port={self.cdp.port}",
                "--remote-debugging-address=127.0.0.1",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            if self.cdp.reachable():
                return {
                    "status": "launched",
                    "pid": proc.pid,
                    "cdp_url": self.cdp.base_url,
                    "version": self.cdp.version().get("Browser"),
                }
            time.sleep(0.5)

        return {
            "status": "launch_timeout",
            "pid": proc.pid,
            "cdp_url": self.cdp.base_url,
            "message": (
                f"Spawned TradingView (pid {proc.pid}), but CDP did not respond within {wait_seconds}s. "
                "If TradingView was already open normally, retry with restart=true."
            ),
        }

    def tv_list_targets(self, _args: dict[str, Any]) -> dict[str, Any]:
        targets = self.cdp.list_targets()
        return {
            "cdp_url": self.cdp.base_url,
            "count": len(targets),
            "targets": [
                {"id": t.get("id"), "type": t.get("type"), "title": t.get("title"), "url": t.get("url")}
                for t in targets
            ],
        }

    def tv_get_chart_state(self, args: dict[str, Any]) -> Any:
        js = """
        (() => {
          const result = {
            title: document.title,
            url: location.href,
            symbol: null,
            resolution: null,
            source: "dom"
          };
          try {
            const api = window.TradingViewApi;
            if (api && typeof api.activeChart === "function") {
              const chart = api.activeChart();
              if (chart) {
                if (typeof chart.symbol === "function") result.symbol = chart.symbol();
                if (typeof chart.resolution === "function") result.resolution = chart.resolution();
                result.source = "TradingViewApi";
              }
            }
          } catch (_) {}
          const symEl = document.querySelector('#header-toolbar-symbol-search [class*="value-"], [data-qa-id*="legend-source-title"], [data-name="legend-source-title"]');
          const tfEl = document.querySelector('#header-toolbar-intervals [aria-checked="true"], #header-toolbar-intervals [class*="isActive"]');
          const legendValues = Array.from(document.querySelectorAll('[data-qa-id="legend-series-item"] [class*="valueValue-"], [data-name="legend-source-item"] [class*="valueValue-"]'))
            .slice(0, 10)
            .map(el => (el.textContent || "").trim())
            .filter(v => v && v !== "∅");
          if (!result.symbol && symEl) result.symbol = (symEl.textContent || "").trim();
          if (!result.resolution && tfEl) result.resolution = (tfEl.textContent || "").trim();
          result.legend_title = symEl ? (symEl.textContent || "").trim() : null;
          result.legend_values = legendValues;
          try {
            const api = window.TradingViewApi;
            if (api && typeof api.chartsCount === "function" && typeof api.chart === "function") {
              const count = api.chartsCount();
              const panes = [];
              for (let i = 0; i < count; i++) {
                const ch = api.chart(i);
                panes.push({
                  pane: i,
                  symbol: ch && typeof ch.symbol === "function" ? ch.symbol() : null,
                  resolution: ch && typeof ch.resolution === "function" ? ch.resolution() : null
                });
              }
              result.panes = panes;
            }
          } catch (_) {}
          return result;
        })()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_set_symbol(self, args: dict[str, Any]) -> Any:
        symbol = self._require_str(args, "symbol").strip()
        if not symbol:
            raise ToolError("symbol must not be empty")
        target_id = args.get("target_id")
        js_sym = json.dumps(symbol)
        js = f"""
        (() => {{
          try {{
            const api = window.TradingViewApi;
            if (api && typeof api.activeChart === "function") {{
              const chart = api.activeChart();
              if (chart && typeof chart.setSymbol === "function") {{
                return new Promise((resolve) => {{
                  try {{
                    chart.setSymbol({js_sym}, () => resolve({{ ok: true, method: "TradingViewApi", symbol: {js_sym} }}));
                    setTimeout(() => resolve({{ ok: true, method: "TradingViewApi", symbol: {js_sym} }}), 1500);
                  }} catch (e) {{
                    resolve({{ ok: false, error: String(e) }});
                  }}
                }});
              }}
            }}
          }} catch (_) {{}}
          return {{ ok: false, reason: "TradingViewApi unavailable" }};
        }})()
        """
        api_result = self.cdp.evaluate_js(js, target_id=target_id)
        if isinstance(api_result, dict) and api_result.get("ok"):
            return api_result

        clicked = self.cdp.evaluate_js(
            "(() => { const b = document.querySelector('#header-toolbar-symbol-search'); if (b) { b.click(); return true; } return false; })()",
            target_id=target_id,
        )
        if clicked:
            time.sleep(0.25)
        self.cdp.insert_text(symbol, target_id=target_id)
        time.sleep(0.2)
        self.cdp.dispatch_key("Enter", target_id=target_id, code="Enter", key_code=13, text="\r")
        return {"ok": True, "method": "keyboard_fallback", "symbol": symbol, "opened_search_button": bool(clicked)}

    def tv_set_timeframe(self, args: dict[str, Any]) -> Any:
        timeframe = self._require_str(args, "timeframe").strip()
        if not timeframe:
            raise ToolError("timeframe must not be empty")
        target_id = args.get("target_id")
        js_tf = json.dumps(timeframe)
        js = f"""
        (() => {{
          try {{
            const api = window.TradingViewApi;
            if (api && typeof api.activeChart === "function") {{
              const chart = api.activeChart();
              if (chart && typeof chart.setResolution === "function") {{
                return new Promise((resolve) => {{
                  try {{
                    chart.setResolution({js_tf}, () => resolve({{ ok: true, method: "TradingViewApi", timeframe: {js_tf} }}));
                    setTimeout(() => resolve({{ ok: true, method: "TradingViewApi", timeframe: {js_tf} }}), 1500);
                  }} catch (e) {{
                    resolve({{ ok: false, error: String(e) }});
                  }}
                }});
              }}
            }}
          }} catch (_) {{}}
          return {{ ok: false, reason: "TradingViewApi unavailable" }};
        }})()
        """
        api_result = self.cdp.evaluate_js(js, target_id=target_id)
        if isinstance(api_result, dict) and api_result.get("ok"):
            return api_result

        self.cdp.evaluate_js(
            "(() => { if (document.activeElement && document.activeElement.tagName === 'INPUT') document.activeElement.blur(); return true; })()",
            target_id=target_id,
        )
        self.cdp.insert_text(timeframe, target_id=target_id)
        time.sleep(0.2)
        self.cdp.dispatch_key("Enter", target_id=target_id, code="Enter", key_code=13, text="\r")
        return {"ok": True, "method": "keyboard_fallback", "timeframe": timeframe}

    def tv_get_indicators(self, args: dict[str, Any]) -> Any:
        js = """
        (() => {
          const domItems = Array.from(document.querySelectorAll('[data-qa-id="legend-source-item"], [data-name="legend-source-item"]')).map((item) => {
            const titleEl = item.querySelector('[data-qa-id*="legend-source-title"], [data-name="legend-source-title"]');
            const title = titleEl ? (titleEl.textContent || "").trim() : "";
            const values = Array.from(item.querySelectorAll('[class*="valueValue-"]'))
              .map(v => (v.textContent || "").trim())
              .filter(v => v && v !== "∅");
            return { title, values };
          }).filter(entry => entry.title.length > 0);
          const apiStudies = [];
          try {
            const api = window.TradingViewApi;
            if (api && typeof api.chartsCount === "function" && typeof api.chart === "function") {
              const count = api.chartsCount();
              for (let i = 0; i < count; i++) {
                const ch = api.chart(i);
                const studies = ch && typeof ch.getAllStudies === "function" ? ch.getAllStudies() : [];
                for (const s of studies) {
                  apiStudies.push({ pane: i, id: s.id, name: s.name });
                }
              }
            }
          } catch (_) {}
          return {
            count: Math.max(domItems.length, apiStudies.length),
            indicators: domItems,
            studies_by_pane: apiStudies
          };
        })()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_get_watchlist(self, args: dict[str, Any]) -> Any:
        js = r"""
        (() => {
          const rows = Array.from(document.querySelectorAll('[data-symbol-full], [data-symbol-short], [class*="symbolName-"]'));
          const seen = new Set();
          const items = [];
          for (const el of rows) {
            const container = el.closest('[data-symbol-full], [role="row"], [class*="listItem-"], [class*="wrap-"]') || el;
            const symbol = container.getAttribute('data-symbol-full') ||
                           container.getAttribute('data-symbol-short') ||
                           (el.textContent || "").trim();
            if (!symbol || symbol === "Symbol" || symbol.length > 40 || seen.has(symbol)) continue;
            seen.add(symbol);
            const textParts = (container.innerText || "").split(/\n+/).map(s => s.trim()).filter(Boolean);
            items.push({ symbol, details: textParts.slice(0, 6) });
            if (items.length >= 100) break;
          }
          return { count: items.length, items };
        })()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_get_strategy_metrics(self, args: dict[str, Any]) -> Any:
        js = r"""
        (() => {
          const reports = [];
          try {
            const api = window.TradingViewApi;
            if (api && typeof api.chartsCount === "function" && typeof api.chart === "function") {
              const count = api.chartsCount();
              for (let i = 0; i < count; i++) {
                const ch = api.chart(i);
                const model = ch && ch._chartWidget && ch._chartWidget.model && ch._chartWidget.model().model();
                if (!model) continue;
                for (const st of ch.getAllStudies()) {
                  const entity = model.dataSourceForId(st.id);
                  const rd = entity && typeof entity.reportData === "function" ? entity.reportData() : null;
                  if (!rd || !rd.performance) continue;
                  const all = rd.performance.all || {};
                  const perf = rd.performance;
                  reports.push({
                    pane: i,
                    symbol: ch.symbol(),
                    resolution: ch.resolution(),
                    strategy: st.name,
                    net_profit_pct: typeof all.netProfitPercent === "number" ? +(all.netProfitPercent * 100).toFixed(2) : null,
                    win_rate_pct: typeof all.percentProfitable === "number" ? +(all.percentProfitable * 100).toFixed(2) : null,
                    profit_factor: typeof all.profitFactor === "number" ? +all.profitFactor.toFixed(3) : null,
                    total_trades: all.totalTrades ?? null,
                    max_drawdown_pct: typeof perf.maxStrategyDrawDownPercent === "number" ? +(perf.maxStrategyDrawDownPercent * 100).toFixed(2) : null,
                    buy_hold_return_pct: typeof perf.buyHoldReturnPercent === "number" ? +(perf.buyHoldReturnPercent * 100).toFixed(2) : null
                  });
                }
              }
            }
          } catch (_) {}
          if (reports.length > 0) {
            return { open: true, source: "reportData", count: reports.length, strategies: reports };
          }
          const panel = document.querySelector('[data-name="backtesting"], [class*="reportContainer-"], [data-dialog-name="backtesting"]');
          if (!panel) {
            return { open: false, message: "No active strategy reportData or Strategy Tester panel found on the chart." };
          }
          const rows = Array.from(panel.querySelectorAll('tr, [class*="containerCell-"]'))
            .map(el => (el.innerText || "").replace(/\s+/g, " ").trim())
            .filter(Boolean)
            .slice(0, 60);
          return { open: true, source: "dom", summary_rows: rows, raw_text: (panel.innerText || "").trim().slice(0, 4000) };
        })()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_get_pine_code(self, args: dict[str, Any]) -> Any:
        js = r"""
        (() => {
          try {
            if (window.monaco && window.monaco.editor && typeof window.monaco.editor.getModels === "function") {
              const models = window.monaco.editor.getModels();
              if (models && models.length > 0) {
                return { open: true, method: "monaco", model_count: models.length, code: models[0].getValue() };
              }
            }
          } catch (_) {}
          const lines = Array.from(document.querySelectorAll('.monaco-editor .view-line')).map(el => el.textContent || "");
          if (lines.length > 0) {
            return {
              open: true,
              method: "dom_lines",
              note: "Only visible viewport lines are returned when Monaco API is not exposed.",
              code: lines.join("\n")
            };
          }
          return { open: false, message: "Pine Script editor not found. Open the Pine Editor panel first." };
        })()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_set_pine_code(self, args: dict[str, Any]) -> Any:
        code = self._require_str(args, "code")
        overwrite = args.get("overwrite") is True
        js_code = json.dumps(code)
        js_overwrite = "true" if overwrite else "false"
        js = f"""
        (() => {{
          try {{
            if (window.monaco && window.monaco.editor && typeof window.monaco.editor.getModels === "function") {{
              const models = window.monaco.editor.getModels();
              if (models && models.length > 0) {{
                const cur = models[0].getValue() || "";
                if (cur.trim().length > 0 && !{js_overwrite}) {{
                  return {{ ok: false, error: "Refusing to overwrite non-empty Pine Editor buffer without overwrite=true (AGENTS.md safety rule)." }};
                }}
                models[0].setValue({js_code});
                return {{ ok: true, method: "monaco", length: ({js_code}).length }};
              }}
            }}
          }} catch (e) {{
            return {{ ok: false, error: String(e) }};
          }}
          return {{ ok: false, error: "Monaco editor model API not found. Make sure the Pine Editor panel is open." }};
        }})()
        """
        res = self.cdp.evaluate_js(js, target_id=args.get("target_id"))
        if not (isinstance(res, dict) and res.get("ok")):
            raise ToolError((res or {}).get("error", "Failed to update Pine Script code."))
        return res

    def tv_screenshot(self, args: dict[str, Any]) -> dict[str, Any]:
        capture = self.cdp.capture_screenshot(target_id=args.get("target_id"), fmt="png")
        b64 = capture["data"]
        target = capture["target"]
        meta: dict[str, Any] = {
            "target_id": target.get("id"),
            "title": target.get("title"),
            "url": target.get("url"),
        }
        save_path = args.get("save_path")
        if isinstance(save_path, str) and save_path.strip():
            expanded = Path(os.path.expanduser(save_path.strip())).resolve()
            overwrite = args.get("overwrite") is True
            if expanded.exists() and not overwrite:
                raise ToolError(f"Refusing to overwrite existing file '{expanded}' without overwrite=true.")
            expanded.parent.mkdir(parents=True, exist_ok=True)
            expanded.write_bytes(base64.b64decode(b64))
            meta["saved_path"] = str(expanded)
        return {
            "content": [
                {"type": "text", "text": json.dumps(meta, indent=2)},
                {"type": "image", "data": b64, "mimeType": "image/png"},
            ]
        }

    def tv_click_text(self, args: dict[str, Any]) -> Any:
        text = self._require_str(args, "text").strip()
        exact = args.get("exact") is True
        js_text = json.dumps(text.lower())
        js_exact = "true" if exact else "false"
        js = f"""
        (() => {{
          const needle = {js_text};
          const exact = {js_exact};
          const candidates = Array.from(document.querySelectorAll('button, [role="button"], [role="tab"], [role="menuitem"], a'));
          const matches = (el) => {{
            const label = ((el.innerText || el.textContent || "") + " " + (el.getAttribute("aria-label") || "")).trim();
            const norm = label.replace(/\\s+/g, " ").toLowerCase();
            if (!norm) return false;
            return exact ? (norm === needle || (el.innerText || "").trim().toLowerCase() === needle) : norm.includes(needle);
          }};
          const visible = candidates.filter((el) => {{
            if (!matches(el)) return false;
            const rect = el.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0;
          }});
          if (visible.length === 0) {{
            return {{ ok: false, message: "No visible clickable element matched: " + needle }};
          }}
          const target = visible[0];
          target.click();
          return {{
            ok: true,
            tag: target.tagName.toLowerCase(),
            text: (target.innerText || target.getAttribute("aria-label") || "").trim().slice(0, 120),
            matched_count: visible.length
          }};
        }})()
        """
        res = self.cdp.evaluate_js(js, target_id=args.get("target_id"))
        if not (isinstance(res, dict) and res.get("ok")):
            raise ToolError((res or {}).get("message", "Element not found."))
        return res

    def tv_press_key(self, args: dict[str, Any]) -> dict[str, Any]:
        key = self._require_str(args, "key")
        mod_list = args.get("modifiers") if isinstance(args.get("modifiers"), list) else []
        modifiers = 0
        for m in mod_list:
            ml = str(m).lower()
            if ml == "alt":
                modifiers |= 1
            elif ml == "ctrl":
                modifiers |= 2
            elif ml == "meta":
                modifiers |= 4
            elif ml == "shift":
                modifiers |= 8

        spec = KEY_DEFINITIONS.get(key.lower())
        if spec:
            self.cdp.dispatch_key(
                spec["key"],
                target_id=args.get("target_id"),
                code=spec["code"],
                key_code=spec["key_code"],
                modifiers=modifiers,
                text=spec.get("text") if modifiers == 0 else None,
            )
        elif len(key) == 1:
            self.cdp.dispatch_key(
                key,
                target_id=args.get("target_id"),
                modifiers=modifiers,
                text=key if modifiers == 0 else None,
            )
        else:
            self.cdp.dispatch_key(key, target_id=args.get("target_id"), modifiers=modifiers)
        return {"ok": True, "key": key, "modifiers": mod_list}

    def tv_evaluate_js(self, args: dict[str, Any]) -> dict[str, Any]:
        expr = self._require_str(args, "expression")
        blocked = ("removeChartFromServer", "deleteScript", "method: \"DELETE\"", "method:'DELETE'")
        for pat in blocked:
            if pat in expr:
                raise ToolError(f"Blocked forbidden destructive operation '{pat}' per AGENTS.md safety rule.")
        return {"result": self.cdp.evaluate_js(expr, target_id=args.get("target_id"))}

    def tv_list_saved_scripts(self, args: dict[str, Any]) -> Any:
        js = """
        (async () => {
          const p = window.TradingViewApi && window.TradingViewApi.pineEditorApi ? window.TradingViewApi.pineEditorApi() : null;
          if (!p || typeof p.listSavedScripts !== "function") {
            throw new Error("TradingViewApi.pineEditorApi() is unavailable on this tab.");
          }
          const list = await p.listSavedScripts();
          const scripts = Array.isArray(list) ? list.map(s => ({
            script_id: s.scriptIdPart || s.id,
            name: s.scriptName || s.name,
            title: s.scriptTitle || s.title,
            version: s.version || null
          })) : [];
          return { count: scripts.length, scripts };
        })()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_save_pine_script(self, args: dict[str, Any]) -> Any:
        name = self._require_str(args, "name").strip()
        code = self._require_str(args, "code")
        script_id = args.get("script_id").strip() if isinstance(args.get("script_id"), str) else ""
        allow_overwrite = args.get("allow_overwrite") is True
        if not name:
            raise ToolError("name must not be empty")
        js_allow = "true" if allow_overwrite else "false"
        js = f"""
        (async () => {{
          const p = window.TradingViewApi && window.TradingViewApi.pineEditorApi ? window.TradingViewApi.pineEditorApi() : null;
          if (!p) throw new Error("TradingViewApi.pineEditorApi() is unavailable on this tab.");
          const name = {json.dumps(name)};
          const source = {json.dumps(code)};
          let targetId = {json.dumps(script_id)};
          if (!targetId) {{
            const list = await p.listSavedScripts();
            const match = Array.isArray(list) ? list.find(x => (x.scriptName || x.name) === name) : null;
            if (match) targetId = match.scriptIdPart || match.id;
          }}
          if (targetId && !{js_allow}) {{
            throw new Error("Refusing to overwrite existing Pine script '" + name + "' (" + targetId + ") without allow_overwrite=true (AGENTS.md safety rule).");
          }}
          let res, action;
          if (targetId) {{
            action = "updated";
            res = await p.saveExistingScript({{ scriptIdPart: targetId, source, name }});
          }} else {{
            action = "created";
            res = await p.saveNewScript({{ source, name }});
          }}
          return {{
            action,
            name,
            success: Boolean(res && res.success),
            script_id: (res && res.metaInfo && res.metaInfo.scriptIdPart) || targetId || null,
            version: (res && res.metaInfo && res.metaInfo.pine && res.metaInfo.pine.version) || null,
            errors: (res && res.compileErrors && res.compileErrors.errors) || [],
            warnings: (res && res.compileErrors && res.compileErrors.warnings) || []
          }};
        }})()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_list_watchlists(self, args: dict[str, Any]) -> Any:
        js = """
        (async () => {
          const resp = await fetch("https://www.tradingview.com/api/v1/symbols_list/all/", { credentials: "include" });
          if (!resp.ok) throw new Error("HTTP " + resp.status + " fetching watchlists");
          const lists = await resp.json();
          const formatted = Array.isArray(lists) ? lists.map(l => ({
            id: l.id,
            name: l.name,
            type: l.type,
            active: Boolean(l.active),
            count: Array.isArray(l.symbols) ? l.symbols.length : 0,
            symbols: l.symbols || []
          })) : [];
          return { count: formatted.length, watchlists: formatted };
        })()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_create_watchlist(self, args: dict[str, Any]) -> Any:
        name = self._require_str(args, "name").strip()
        symbols = args.get("symbols")
        if not name:
            raise ToolError("name must not be empty")
        if not (isinstance(symbols, list) and all(isinstance(s, str) for s in symbols)):
            raise ToolError("symbols must be an array of strings")
        js = f"""
        (async () => {{
          const resp = await fetch("https://www.tradingview.com/api/v1/symbols_list/custom/", {{
            method: "POST",
            credentials: "include",
            headers: {{ "Content-Type": "application/json" }},
            body: JSON.stringify({{ name: {json.dumps(name)}, symbols: {json.dumps(symbols)} }})
          }});
          const body = await resp.json();
          if (!resp.ok) throw new Error("HTTP " + resp.status + ": " + JSON.stringify(body));
          return {{ id: body.id, name: body.name, symbols: body.symbols }};
        }})()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_get_alerts(self, args: dict[str, Any]) -> Any:
        js = r"""
        (async () => {
          const alertsBtn = document.querySelector('[data-name="alerts"]');
          const panelBefore = document.querySelector('[class*="widgetbar-pages"]')?.innerText || "";
          let toggled = false;
          if (alertsBtn && !panelBefore.startsWith("Alerts\nLog")) {
            alertsBtn.click();
            toggled = true;
            await new Promise(r => setTimeout(r, 700));
          }
          const text = (document.querySelector('[class*="widgetbar-pages"]')?.innerText || "").trim();
          const activeCount = (text.match(/\bActive\b/g) || []).length;
          const stoppedCount = (text.match(/Stopped/g) || []).length;
          if (toggled && document.querySelector('[data-name="base"]')) {
            document.querySelector('[data-name="base"]').click();
          }
          return { active_count: activeCount, stopped_count: stoppedCount, raw_text: text.slice(0, 3000) };
        })()
        """
        return self.cdp.evaluate_js(js, target_id=args.get("target_id"))

    def tv_watchlist_report(self, args: dict[str, Any]) -> dict[str, Any]:
        target_id = args.get("target_id")
        raw_wl = args.get("watchlists")
        wl_names = [str(w) for w in raw_wl] if isinstance(raw_wl, list) and raw_wl else ["Mag 7 Tech"]

        raw_syms = args.get("symbols")
        if isinstance(raw_syms, list) and raw_syms:
            tickers = [str(s) for s in raw_syms]
        else:
            all_lists = self.tv_list_watchlists({"target_id": target_id})
            lists = all_lists.get("watchlists", []) if isinstance(all_lists, dict) else []
            seen: set[str] = set()
            tickers = []
            for item in lists:
                if item.get("name") not in wl_names:
                    continue
                for sym in item.get("symbols") or []:
                    if not isinstance(sym, str) or sym.startswith("###") or sym in seen:
                        continue
                    seen.add(sym)
                    tickers.append(sym)

        if not tickers:
            raise ToolError(f"No tickers found for watchlists: {', '.join(wl_names)}")

        scanner_path = self._repo_root / "scripts" / "watchlist_scanner.js"
        scanner_fn = scanner_path.read_text(encoding="utf-8")

        stocks: list[dict[str, Any]] = []
        for i in range(0, len(tickers), 7):
            batch = tickers[i : i + 7]
            expr = f"({scanner_fn})({json.dumps(batch)})"
            part = self.cdp.evaluate_js(expr, target_id=target_id)
            if isinstance(part, list):
                stocks.extend(part)

        stocks.sort(key=lambda s: (1 if "error" in s else 0, -(s.get("weighted_score") if isinstance(s.get("weighted_score"), (int, float)) else -999), -(s.get("rsi_14") if isinstance(s.get("rsi_14"), (int, float)) else 0)))

        buy_count = sum(
            1
            for s in stocks
            if isinstance(s.get("weighted_score"), (int, float))
            and s["weighted_score"] >= 60
            and "BUY" in str(s.get("advice", ""))
        )
        sell_count = sum(
            1 for s in stocks if isinstance(s.get("weighted_score"), (int, float)) and s["weighted_score"] <= -20
        )
        hold_count = len(stocks) - buy_count - sell_count
        high_risk = sum(1 for s in stocks if s.get("risk_level") in ("HIGH", "EXTREME"))

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "watchlists": wl_names,
            "count": len(stocks),
            "summary": {
                "strong_buy_or_buy": buy_count,
                "hold": hold_count,
                "sell_or_trim": sell_count,
                "high_or_extreme_risk": high_risk,
            },
            "stocks": stocks,
        }

    @staticmethod
    def _require_str(args: dict[str, Any], name: str) -> str:
        val = args.get(name)
        if not isinstance(val, str):
            raise ToolError(f"Missing or invalid string parameter '{name}'")
        return val

    def _read_app_version(self) -> str | None:
        plist = os.path.join(self.app_path, "Contents", "Info.plist")
        if not os.path.exists(plist):
            return None
        try:
            proc = subprocess.run(
                ["defaults", "read", plist, "CFBundleShortVersionString"],
                capture_output=True,
                text=True,
                check=False,
            )
            return proc.stdout.strip() if proc.returncode == 0 else None
        except Exception:
            return None

    @staticmethod
    def _tradingview_running() -> bool:
        try:
            proc = subprocess.run(
                ["pgrep", "-x", "TradingView"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            return proc.returncode == 0
        except Exception:
            return False
