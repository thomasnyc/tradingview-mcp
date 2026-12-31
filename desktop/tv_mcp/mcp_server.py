"""Minimal zero-dependency MCP stdio JSON-RPC 2.0 server."""

from __future__ import annotations

import json
import sys
from typing import Any, Callable, TextIO

from .cdp_client import CDPError


class ToolError(RuntimeError):
    """Raised when a tool receives invalid arguments or encounters an operational error."""


SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


class MCPServer:
    """Handles newline-delimited JSON-RPC 2.0 MCP requests over stdio streams."""

    def __init__(
        self,
        name: str,
        version: str,
        tools: list[dict[str, Any]],
        stdin: TextIO | None = None,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
    ) -> None:
        self.name = name
        self.version = version
        self.tools = tools
        self._tools_by_name = {t["name"]: t for t in tools}
        self._stdin = stdin if stdin is not None else sys.stdin
        self._stdout = stdout if stdout is not None else sys.stdout
        self._stderr = stderr if stderr is not None else sys.stderr
        self._initialized = False

    def run(self) -> None:
        for line in self._stdin:
            stripped = line.strip()
            if not stripped:
                continue
            response = self.handle_raw_line(stripped)
            if response is not None:
                self._write_message(response)

    def handle_raw_line(self, line: str) -> dict[str, Any] | None:
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            return self._error_response(None, -32700, f"Parse error: {exc}")
        try:
            return self.handle_message(msg)
        except Exception as exc:
            self._stderr.write(f"[tradingview-mcp] Unexpected error: {type(exc).__name__}: {exc}\n")
            self._stderr.flush()
            return self._error_response(None, -32603, f"Internal error: {exc}")

    def handle_message(self, msg: Any) -> dict[str, Any] | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            req_id = msg.get("id") if isinstance(msg, dict) else None
            return self._error_response(req_id, -32600, "Invalid Request")

        req_id = msg.get("id")
        method = msg["method"]
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

        if "id" not in msg or req_id is None:
            self._handle_notification(method)
            return None

        if method == "initialize":
            return self._handle_initialize(req_id, params)
        if method == "ping":
            return self._result_response(req_id, {})
        if method == "tools/list":
            return self._handle_tools_list(req_id)
        if method == "tools/call":
            return self._handle_tools_call(req_id, params)
        if method == "resources/list":
            return self._result_response(req_id, {"resources": []})
        if method == "prompts/list":
            return self._result_response(req_id, {"prompts": []})

        return self._error_response(req_id, -32601, f"Method not found: {method}")

    def _handle_notification(self, method: str) -> None:
        if method == "notifications/initialized":
            self._initialized = True

    def _handle_initialize(self, req_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        requested = str(params.get("protocolVersion", ""))
        negotiated = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
        return self._result_response(
            req_id,
            {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": self.name, "version": self.version},
            },
        )

    def _handle_tools_list(self, req_id: Any) -> dict[str, Any]:
        specs = [
            {
                "name": t["name"],
                "description": t["description"],
                "inputSchema": t["inputSchema"],
            }
            for t in self.tools
        ]
        return self._result_response(req_id, {"tools": specs})

    def _handle_tools_call(self, req_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        tool_name = params.get("name")
        args = params.get("arguments")
        if args is None:
            args = {}
        if not isinstance(tool_name, str) or not isinstance(args, dict):
            return self._error_response(
                req_id, -32602, "Invalid params: expected string 'name' and object 'arguments'"
            )
        tool = self._tools_by_name.get(tool_name)
        if tool is None:
            return self._error_response(req_id, -32602, f"Unknown tool: {tool_name}")

        handler: Callable[[dict[str, Any]], Any] = tool["handler"]
        try:
            result = handler(args)
            return self._result_response(req_id, self._normalize_tool_result(result))
        except (ToolError, CDPError) as exc:
            return self._result_response(
                req_id,
                {"content": [{"type": "text", "text": str(exc)}], "isError": True},
            )
        except Exception as exc:
            self._stderr.write(f"[tradingview-mcp] Tool '{tool_name}' failed: {type(exc).__name__}: {exc}\n")
            self._stderr.flush()
            return self._result_response(
                req_id,
                {"content": [{"type": "text", "text": f"Tool error ({tool_name}): {exc}"}], "isError": True},
            )

    def _normalize_tool_result(self, result: Any) -> dict[str, Any]:
        if isinstance(result, dict) and isinstance(result.get("content"), list):
            return result
        if isinstance(result, str):
            return {"content": [{"type": "text", "text": result}]}
        return {"content": [{"type": "text", "text": json.dumps(result, indent=2)}]}

    @staticmethod
    def _result_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    def _write_message(self, msg: dict[str, Any]) -> None:
        self._stdout.write(json.dumps(msg) + "\n")
        self._stdout.flush()
