"""Unit and end-to-end stdio tests for the Python TradingView Desktop MCP server."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tv_mcp.cdp_client import CDPClient, CDPError  # noqa: E402
from tv_mcp.mcp_server import MCPServer  # noqa: E402
from tv_mcp.tradingview_tools import TradingViewTools  # noqa: E402

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class MockCDPServer:
    """Loopback mock HTTP + RFC 6455 WebSocket CDP server."""

    def __init__(self, ws_handler: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        self._ws_handler = ws_handler
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self.port = self._sock.getsockname()[1]
        self._sock.listen(8)
        self._running = True
        self.received_commands: list[dict[str, Any]] = []
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        try:
            self._sock.close()
        except OSError:
            pass
        self._thread.join(timeout=2)

    def _accept_loop(self) -> None:
        while self._running:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                break
            threading.Thread(target=self._handle_client, args=(conn,), daemon=True).start()

    def _handle_client(self, conn: socket.socket) -> None:
        try:
            raw = b""
            while b"\r\n\r\n" not in raw:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                raw += chunk
            head = raw.split(b"\r\n\r\n", 1)[0].decode("utf-8", errors="replace")
            lines = head.split("\r\n")
            path = lines[0].split(" ", 2)[1]
            headers: dict[str, str] = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            if headers.get("upgrade", "").lower() == "websocket":
                self._handle_ws(conn, headers)
            elif path == "/json/version":
                body = json.dumps(
                    {
                        "Browser": "Chrome/156.0.8078.75",
                        "Protocol-Version": "1.3",
                        "webSocketDebuggerUrl": f"ws://127.0.0.1:{self.port}/devtools/browser/mock",
                    }
                ).encode("utf-8")
                self._send_http_json(conn, body)
            elif path == "/json/list":
                body = json.dumps(
                    [
                        {
                            "id": "other-1",
                            "type": "page",
                            "title": "Settings",
                            "url": "app://settings",
                            "webSocketDebuggerUrl": f"ws://127.0.0.1:{self.port}/devtools/page/other-1",
                        },
                        {
                            "id": "chart-1",
                            "type": "page",
                            "title": "AAPL 343.51",
                            "url": "https://www.tradingview.com/chart/abc123/",
                            "webSocketDebuggerUrl": f"ws://127.0.0.1:{self.port}/devtools/page/chart-1",
                        },
                    ]
                ).encode("utf-8")
                self._send_http_json(conn, body)
            else:
                conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
        except Exception:
            pass
        finally:
            conn.close()

    @staticmethod
    def _send_http_json(conn: socket.socket, body: bytes) -> None:
        conn.sendall(
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Type: application/json\r\n"
            + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode("ascii")
            + body
        )

    def _handle_ws(self, conn: socket.socket, headers: dict[str, str]) -> None:
        key = headers["sec-websocket-key"]
        accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii")).digest()).decode("ascii")
        conn.sendall(
            (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            ).encode("ascii")
        )
        while True:
            opcode, payload = self._read_frame(conn)
            if opcode is None or opcode == 0x8:
                break
            if opcode == 0x9:
                self._write_frame(conn, 0xA, payload)
                continue
            if opcode != 0x1:
                continue
            msg = json.loads(payload.decode("utf-8"))
            self.received_commands.append(msg)
            self._write_frame(conn, 0x1, json.dumps({"method": "Runtime.consoleAPICalled", "params": {}}).encode("utf-8"))
            self._write_frame(conn, 0x9, b"hi")
            resp_bytes = json.dumps(self._ws_handler(msg)).encode("utf-8")
            if len(resp_bytes) > 150:
                mid = len(resp_bytes) // 2
                self._write_frame(conn, 0x1, resp_bytes[:mid], fin=False)
                self._write_frame(conn, 0x0, resp_bytes[mid:], fin=True)
            else:
                self._write_frame(conn, 0x1, resp_bytes)

    @staticmethod
    def _recv_exact(conn: socket.socket, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                return b""
            buf.extend(chunk)
        return bytes(buf)

    def _read_frame(self, conn: socket.socket) -> tuple[int | None, bytes]:
        head = self._recv_exact(conn, 2)
        if len(head) < 2:
            return None, b""
        b0, b1 = head
        opcode = b0 & 0x0F
        masked = bool(b1 & 0x80)
        length = b1 & 0x7F
        if length == 126:
            (length,) = struct.unpack("!H", self._recv_exact(conn, 2))
        elif length == 127:
            (length,) = struct.unpack("!Q", self._recv_exact(conn, 8))
        mask = self._recv_exact(conn, 4) if masked else None
        payload = self._recv_exact(conn, length) if length else b""
        if mask:
            payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        return opcode, payload

    @staticmethod
    def _write_frame(conn: socket.socket, opcode: int, data: bytes, fin: bool = True) -> None:
        b0 = (0x80 if fin else 0x00) | opcode
        length = len(data)
        if length < 126:
            header = struct.pack("!BB", b0, length)
        elif length <= 0xFFFF:
            header = struct.pack("!BBH", b0, 126, length)
        else:
            header = struct.pack("!BBQ", b0, 127, length)
        conn.sendall(header + data)


class TradingViewPythonMCPTest(unittest.TestCase):
    def setUp(self) -> None:
        def handler(cmd: dict[str, Any]) -> dict[str, Any]:
            method = cmd.get("method")
            if method == "Runtime.evaluate":
                expr = cmd["params"]["expression"]
                if "THROW_ERR" in expr:
                    return {
                        "id": cmd["id"],
                        "result": {
                            "result": {"type": "object", "subtype": "error"},
                            "exceptionDetails": {
                                "text": "Uncaught",
                                "exception": {"description": "ReferenceError: boom is not defined"},
                            },
                        },
                    }
                if "setSymbol" in expr:
                    return {
                        "id": cmd["id"],
                        "result": {"result": {"type": "object", "value": {"ok": True, "symbol": "NASDAQ:NVDA"}}},
                    }
                if "legend_values" in expr:
                    return {
                        "id": cmd["id"],
                        "result": {
                            "result": {
                                "type": "object",
                                "value": {"symbol": "NASDAQ:AAPL", "resolution": "1D", "source": "TradingViewApi"},
                            }
                        },
                    }
                return {
                    "id": cmd["id"],
                    "result": {"result": {"type": "string", "value": "ok:" + ("x" * 200)}},
                }
            if method == "Page.captureScreenshot":
                return {
                    "id": cmd["id"],
                    "result": {"data": base64.b64encode(b"\x89PNG\r\n\x1a\nFAKE").decode("ascii")},
                }
            if method in ("Input.dispatchKeyEvent", "Input.insertText"):
                return {"id": cmd["id"], "result": {}}
            return {"id": cmd["id"], "error": {"code": -32601, "message": f"Unknown: {method}"}}

        self.mock = MockCDPServer(handler)
        self.cdp = CDPClient(host="127.0.0.1", port=self.mock.port, timeout=5)
        self.tools = TradingViewTools(cdp_client=self.cdp)
        self.server = MCPServer(
            name="tradingview-desktop-mcp",
            version="0.2.0",
            tools=self.tools.definitions(),
            stdin=io.StringIO(),
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )

    def tearDown(self) -> None:
        self.mock.stop()

    def test_rejects_non_loopback_host_and_bad_port(self) -> None:
        with self.assertRaises(CDPError):
            CDPClient(host="example.com", port=9222)
        with self.assertRaises(CDPError):
            CDPClient(host="127.0.0.1", port=0)

    def test_selects_chart_target(self) -> None:
        self.assertEqual(self.cdp.select_chart_target()["id"], "chart-1")

    def test_initialize_tools_list_and_errors(self) -> None:
        init = self.server.handle_message(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}
        )
        self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
        self.assertIsNone(self.server.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        lst = self.server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in lst["result"]["tools"]]
        self.assertEqual(len(names), 21)
        self.assertIn("tv_watchlist_report", names)
        self.assertIn("tv_save_pine_script", names)

        parse_err = self.server.handle_raw_line("{bad json")
        self.assertEqual(parse_err["error"]["code"], -32700)

        unk = self.server.handle_message(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "nope", "arguments": {}}}
        )
        self.assertEqual(unk["error"]["code"], -32602)

    def test_fragmented_ws_and_js_error(self) -> None:
        ok = self.server.handle_message(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "tv_evaluate_js", "arguments": {"expression": "'hi'"}}}
        )
        self.assertFalse(ok["result"].get("isError", False))
        self.assertEqual(json.loads(ok["result"]["content"][0]["text"])["result"], "ok:" + ("x" * 200))

        err = self.server.handle_message(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "tv_evaluate_js", "arguments": {"expression": "THROW_ERR"}}}
        )
        self.assertTrue(err["result"]["isError"])
        self.assertIn("ReferenceError", err["result"]["content"][0]["text"])

    def test_screenshot_and_save_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "shot.png")
            res = self.server.handle_message(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "tv_screenshot", "arguments": {"save_path": out}}}
            )
            content = res["result"]["content"]
            self.assertEqual(content[1]["type"], "image")
            self.assertTrue(Path(out).read_bytes().startswith(b"\x89PNG"))

    def test_stdio_subprocess_end_to_end(self) -> None:
        payload = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "tv_status", "arguments": {}}}),
            ]
        ) + "\n"
        env = dict(os.environ, TV_CDP_HOST="127.0.0.1", TV_CDP_PORT=str(self.mock.port))
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "server.py")],
            input=payload,
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(lines[1]["result"], {})
        status = json.loads(lines[2]["result"]["content"][0]["text"])
        self.assertTrue(status["cdp_connected"])
        self.assertTrue(status["installed"])


if __name__ == "__main__":
    unittest.main()
