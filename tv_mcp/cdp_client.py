"""Minimal, zero-dependency loopback CDP HTTP + RFC 6455 WebSocket client."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import socket
import struct
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterator
from contextlib import contextmanager


class CDPError(RuntimeError):
    """Raised on Chrome DevTools Protocol connection, framing, or JS errors."""


LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

OPCODE_CONT = 0x0
OPCODE_TEXT = 0x1
OPCODE_BIN = 0x2
OPCODE_CLOSE = 0x8
OPCODE_PING = 0x9
OPCODE_PONG = 0xA


def is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    return host.lower() in LOOPBACK_HOSTS


class WebSocketClient:
    """Zero-dependency RFC 6455 WebSocket client restricted to loopback ws:// URLs."""

    def __init__(self, ws_url: str, timeout: float = 45.0) -> None:
        self._uri = urllib.parse.urlparse(ws_url)
        if self._uri.scheme != "ws":
            raise CDPError(f"Unsupported WebSocket scheme: {self._uri.scheme}")
        if not is_loopback_host(self._uri.hostname):
            raise CDPError(f"Refusing non-loopback WebSocket host: {self._uri.hostname}")

        self._host = self._uri.hostname or "127.0.0.1"
        self._port = self._uri.port or 80
        self._timeout = timeout
        self._sock: socket.socket | None = None
        self._buf = bytearray()

    def connect(self) -> "WebSocketClient":
        try:
            sock = socket.create_connection((self._host, self._port), timeout=min(5.0, self._timeout))
            sock.settimeout(self._timeout)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self._sock = sock

            path = self._uri.path or "/"
            if self._uri.query:
                path = f"{path}?{self._uri.query}"
            host_header = f"[{self._host}]:{self._port}" if ":" in self._host else f"{self._host}:{self._port}"
            key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")

            request = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host_header}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n"
                "\r\n"
            )
            sock.sendall(request.encode("ascii"))

            header_text = self._read_http_headers()
            lines = header_text.split("\r\n")
            status_line = lines[0] if lines else ""
            if " 101 " not in status_line:
                raise CDPError(f"WebSocket upgrade failed: {status_line}")

            headers: dict[str, str] = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            expected_accept = base64.b64encode(
                hashlib.sha1((key + WS_GUID).encode("ascii")).digest()
            ).decode("ascii")
            if headers.get("sec-websocket-accept") != expected_accept:
                raise CDPError("Invalid Sec-WebSocket-Accept header from CDP endpoint")

            return self
        except Exception:
            self.close()
            raise

    def send_text(self, text: str) -> None:
        self._send_frame(OPCODE_TEXT, text.encode("utf-8"))

    def receive_text(self) -> str:
        message_opcode: int | None = None
        fragments = bytearray()

        while True:
            fin, opcode, payload = self._read_frame()
            if opcode == OPCODE_PING:
                self._send_frame(OPCODE_PONG, payload)
            elif opcode == OPCODE_PONG:
                continue
            elif opcode == OPCODE_CLOSE:
                try:
                    self._send_frame(OPCODE_CLOSE, b"")
                except Exception:
                    pass
                raise CDPError("WebSocket connection closed by TradingView")
            elif opcode in (OPCODE_TEXT, OPCODE_BIN):
                message_opcode = opcode
                fragments = bytearray(payload)
                if fin:
                    break
            elif opcode == OPCODE_CONT:
                if message_opcode is None:
                    raise CDPError("Unexpected continuation WebSocket frame")
                fragments.extend(payload)
                if fin:
                    break

        return fragments.decode("utf-8", errors="replace")

    def close(self) -> None:
        if self._sock is None:
            return
        try:
            self._send_frame(OPCODE_CLOSE, b"")
        except Exception:
            pass
        finally:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

    def _read_http_headers(self) -> str:
        assert self._sock is not None
        while b"\r\n\r\n" not in self._buf:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise CDPError("CDP WebSocket closed during HTTP upgrade handshake")
            self._buf.extend(chunk)
            if len(self._buf) > 65536:
                raise CDPError("WebSocket HTTP headers exceeded limit")
        idx = self._buf.index(b"\r\n\r\n")
        raw_headers = bytes(self._buf[:idx])
        del self._buf[: idx + 4]
        return raw_headers.decode("utf-8", errors="replace")

    def _read_exact(self, num_bytes: int) -> bytes:
        assert self._sock is not None
        if num_bytes == 0:
            return b""
        try:
            while len(self._buf) < num_bytes:
                chunk = self._sock.recv(max(num_bytes - len(self._buf), 65536))
                if not chunk:
                    raise CDPError("CDP WebSocket closed unexpectedly")
                self._buf.extend(chunk)
        except socket.timeout as exc:
            raise CDPError(f"Timed out waiting for CDP WebSocket response ({self._timeout}s)") from exc
        data = bytes(self._buf[:num_bytes])
        del self._buf[:num_bytes]
        return data

    def _read_frame(self) -> tuple[bool, int, bytes]:
        b0, b1 = self._read_exact(2)
        fin = bool(b0 & 0x80)
        opcode = b0 & 0x0F
        masked = bool(b1 & 0x80)
        length = b1 & 0x7F

        if length == 126:
            (length,) = struct.unpack("!H", self._read_exact(2))
        elif length == 127:
            (length,) = struct.unpack("!Q", self._read_exact(8))

        mask_key = self._read_exact(4) if masked else None
        payload = self._read_exact(length)
        if mask_key:
            payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
        return fin, opcode, payload

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        if self._sock is None:
            raise CDPError("WebSocket is not connected")
        length = len(payload)
        first = 0x80 | opcode
        if length < 126:
            header = struct.pack("!BB", first, 0x80 | length)
        elif length <= 0xFFFF:
            header = struct.pack("!BBH", first, 0x80 | 126, length)
        else:
            header = struct.pack("!BBQ", first, 0x80 | 127, length)

        mask_key = secrets.token_bytes(4)
        masked_payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
        self._sock.sendall(header + mask_key + masked_payload)


class CDPSession:
    """Reusable single-connection CDP WebSocket session."""

    def __init__(self, client: "CDPClient", ws: WebSocketClient) -> None:
        self._client = client
        self._ws = ws

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        request_id = self._client.next_id()
        self._ws.send_text(json.dumps({"id": request_id, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self._ws.receive_text())
            if msg.get("id") != request_id:
                continue
            if "error" in msg:
                err = msg["error"]
                raise CDPError(f"CDP error in {method}: {err.get('message')} (code {err.get('code')})")
            return msg.get("result") or {}

    def evaluate_js(self, expression: str, await_promise: bool = True) -> Any:
        result = self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": await_promise,
                "userGesture": True,
            },
        )
        return self._client.handle_evaluate_result(result)


class CDPClient:
    """HTTP + WebSocket Chrome DevTools Protocol client for TradingView Desktop."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        timeout: float | None = None,
    ) -> None:
        resolved_host = host if host is not None else os.environ.get("TV_CDP_HOST", "127.0.0.1")
        resolved_port = port if port is not None else int(os.environ.get("TV_CDP_PORT", "9222"))
        resolved_timeout = timeout if timeout is not None else float(os.environ.get("TV_CDP_TIMEOUT", "45"))

        if not is_loopback_host(resolved_host):
            raise CDPError(
                f"Refusing non-loopback CDP host '{resolved_host}'. "
                "Only 127.0.0.1, localhost, or ::1 are allowed."
            )
        if not (1 <= resolved_port <= 65535):
            raise CDPError(f"Invalid CDP port '{resolved_port}'. Must be between 1 and 65535.")

        self.host = resolved_host
        self.port = resolved_port
        self.timeout = resolved_timeout if resolved_timeout > 0 else 45.0
        self._msg_id = 0

    @property
    def base_url(self) -> str:
        formatted_host = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{formatted_host}:{self.port}"

    def next_id(self) -> int:
        self._msg_id += 1
        return self._msg_id

    def reachable(self) -> bool:
        try:
            self.version()
            return True
        except CDPError:
            return False

    def version(self) -> dict[str, Any]:
        data = self._http_get_json("/json/version")
        return data if isinstance(data, dict) else {}

    def list_targets(self) -> list[dict[str, Any]]:
        data = self._http_get_json("/json/list")
        return data if isinstance(data, list) else []

    def select_chart_target(self, target_id: str | None = None) -> dict[str, Any]:
        targets = self.list_targets()
        if target_id:
            match = next((t for t in targets if t.get("id") == target_id), None)
            if not match:
                raise CDPError(f"Target '{target_id}' not found. Call tv_list_targets to see active targets.")
            if not match.get("webSocketDebuggerUrl"):
                raise CDPError(f"Target '{target_id}' has no webSocketDebuggerUrl.")
            return match

        pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
        chart_page = next((t for t in pages if "tradingview.com/chart" in str(t.get("url", ""))), None)
        tv_page = next((t for t in pages if "tradingview.com" in str(t.get("url", ""))), None)
        selected = chart_page or tv_page or (pages[0] if pages else None)
        if not selected:
            raise CDPError(f"No inspectable TradingView page target found on {self.base_url}.")
        return selected

    @contextmanager
    def with_session(self, ws_url: str) -> Iterator[CDPSession]:
        ws = WebSocketClient(ws_url, timeout=self.timeout).connect()
        try:
            yield CDPSession(self, ws)
        finally:
            ws.close()

    def send_command(self, ws_url: str, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with self.with_session(ws_url) as session:
            return session.call(method, params)

    def evaluate_js(
        self,
        expression: str,
        target_id: str | None = None,
        await_promise: bool = True,
    ) -> Any:
        target = self.select_chart_target(target_id)
        with self.with_session(target["webSocketDebuggerUrl"]) as session:
            return session.evaluate_js(expression, await_promise=await_promise)

    def dispatch_key(
        self,
        key: str,
        target_id: str | None = None,
        code: str | None = None,
        key_code: int | None = None,
        modifiers: int = 0,
        text: str | None = None,
    ) -> bool:
        target = self.select_chart_target(target_id)
        with self.with_session(target["webSocketDebuggerUrl"]) as session:
            down_params: dict[str, Any] = {"type": "keyDown", "key": key, "modifiers": modifiers}
            up_params: dict[str, Any] = {"type": "keyUp", "key": key, "modifiers": modifiers}
            if code:
                down_params["code"] = code
                up_params["code"] = code
            if key_code is not None:
                down_params["windowsVirtualKeyCode"] = key_code
                down_params["nativeVirtualKeyCode"] = key_code
                up_params["windowsVirtualKeyCode"] = key_code
                up_params["nativeVirtualKeyCode"] = key_code
            if text is not None:
                down_params["text"] = text
            session.call("Input.dispatchKeyEvent", down_params)
            session.call("Input.dispatchKeyEvent", up_params)
        return True

    def insert_text(self, text: str, target_id: str | None = None) -> bool:
        target = self.select_chart_target(target_id)
        self.send_command(target["webSocketDebuggerUrl"], "Input.insertText", {"text": str(text)})
        return True

    def capture_screenshot(self, target_id: str | None = None, fmt: str = "png") -> dict[str, Any]:
        target = self.select_chart_target(target_id)
        result = self.send_command(target["webSocketDebuggerUrl"], "Page.captureScreenshot", {"format": fmt})
        data = result.get("data")
        if not data:
            raise CDPError("Page.captureScreenshot returned no image data.")
        return {"target": target, "data": data, "format": fmt}

    def handle_evaluate_result(self, result: dict[str, Any]) -> Any:
        if "exceptionDetails" in result and result["exceptionDetails"]:
            details = result["exceptionDetails"]
            exc = details.get("exception") or {}
            message = exc.get("description") or details.get("text") or "JavaScript evaluation error"
            raise CDPError(f"JavaScript error: {message}")
        remote = result.get("result") or {}
        if "value" in remote:
            return remote["value"]
        if remote.get("type") == "undefined":
            return None
        return remote.get("description") or remote

    def _http_get_json(self, path: str) -> Any:
        url = self.base_url + path
        req = urllib.request.Request(url, method="GET")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=min(3.0, self.timeout)) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            raise CDPError(f"HTTP {exc.code} from {url}: {exc.reason}") from exc
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise CDPError(
                f"Cannot connect to TradingView CDP at {self.base_url} ({type(exc).__name__}: {exc}). "
                f"Launch TradingView with --remote-debugging-port={self.port} "
                "--remote-debugging-address=127.0.0.1 or call tv_launch."
            ) from exc

        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CDPError(f"Invalid JSON from {url}: {exc}") from exc
