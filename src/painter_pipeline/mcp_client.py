from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Sequence


class McpError(RuntimeError):
    pass


class StdioMcpClient:
    """Minimal newline-delimited JSON-RPC client for an MCP stdio server."""

    def __init__(
        self,
        command: Sequence[str],
        *,
        env: dict[str, str] | None = None,
        cwd: Path | None = None,
        client_name: str = "painter-pipeline",
        client_version: str = "0.1.0",
        default_timeout: float = 60.0,
    ) -> None:
        self.command = list(command)
        self.env = env
        self.cwd = cwd
        self.client_name = client_name
        self.client_version = client_version
        self.default_timeout = default_timeout
        self._proc: subprocess.Popen[str] | None = None
        self._condition = threading.Condition()
        self._responses: dict[int, dict[str, Any]] = {}
        self._notifications: list[dict[str, Any]] = []
        self._protocol_noise: list[str] = []
        self._reader_error: BaseException | None = None
        self._closed = False
        self._next_id = 1
        self._write_lock = threading.Lock()
        self._stderr_tail: deque[str] = deque(maxlen=60)
        self.server_info: dict[str, Any] = {}
        self.protocol_version: str | None = None

    def __enter__(self) -> "StdioMcpClient":
        try:
            self.start()
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def start(self) -> None:
        if self._proc is not None:
            raise McpError("MCP client already started")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            self._proc = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                cwd=str(self.cwd) if self.cwd else None,
                env=self.env,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise McpError(f"Could not start MCP server {self.command!r}: {exc}") from exc
        threading.Thread(target=self._read_stdout, name="mcp-stdout", daemon=True).start()
        threading.Thread(target=self._read_stderr, name="mcp-stderr", daemon=True).start()
        result = self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": self.client_name, "version": self.client_version},
            },
            timeout=min(20.0, self.default_timeout),
        )
        self.server_info = result.get("serverInfo", {})
        self.protocol_version = result.get("protocolVersion")
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _read_stdout(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        try:
            for raw_line in self._proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    self._protocol_noise.append(line[:500])
                    continue
                if not isinstance(message, dict):
                    self._protocol_noise.append(line[:500])
                    continue
                with self._condition:
                    if "id" in message and ("result" in message or "error" in message):
                        self._responses[int(message["id"])] = message
                    elif "id" in message and "method" in message:
                        # This client supplies no roots/sampling/elicitation callbacks.
                        try:
                            self._send(
                                {
                                    "jsonrpc": "2.0",
                                    "id": message["id"],
                                    "error": {
                                        "code": -32601,
                                        "message": "Requested client method is not supported",
                                    },
                                }
                            )
                        except Exception:
                            pass
                    else:
                        self._notifications.append(message)
                    self._condition.notify_all()
        except BaseException as exc:  # pragma: no cover - defensive thread boundary
            self._reader_error = exc
        finally:
            with self._condition:
                self._closed = True
                self._condition.notify_all()

    def _read_stderr(self) -> None:
        assert self._proc is not None and self._proc.stderr is not None
        try:
            for line in self._proc.stderr:
                self._stderr_tail.append(line.rstrip()[:600])
        except Exception:
            pass

    def _send(self, payload: dict[str, Any]) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None or proc.stdin.closed:
            raise McpError("MCP server stdin is closed")
        line = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._write_lock:
            try:
                proc.stdin.write(line)
                proc.stdin.flush()
            except (BrokenPipeError, OSError, ValueError) as exc:
                raise McpError(self._startup_context(f"Could not write to MCP server: {exc}")) from exc

    def _startup_context(self, message: str) -> str:
        stderr = " | ".join(list(self._stderr_tail)[-8:])
        noise = " | ".join(self._protocol_noise[-3:])
        extra = f" stderr={stderr!r}" if stderr else ""
        if noise:
            extra += f" stdout_noise={noise!r}"
        return message + extra

    def request(self, method: str, params: dict[str, Any], *, timeout: float | None = None) -> dict[str, Any]:
        if self._proc is None:
            raise McpError("MCP client not started")
        request_id = self._next_id
        self._next_id += 1
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        deadline = time.monotonic() + (self.default_timeout if timeout is None else timeout)
        with self._condition:
            while request_id not in self._responses:
                if self._closed:
                    detail = f" reader_error={self._reader_error!r}" if self._reader_error else ""
                    raise McpError(self._startup_context(f"MCP server closed while waiting for {method}.{detail}"))
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise McpError(self._startup_context(f"Timed out after {timeout or self.default_timeout}s waiting for MCP {method}"))
                self._condition.wait(remaining)
            response = self._responses.pop(request_id)
        if "error" in response:
            raise McpError(f"MCP {method} failed: {json.dumps(response['error'], ensure_ascii=False)}")
        result = response.get("result")
        if not isinstance(result, dict):
            raise McpError(f"MCP {method} returned a non-object result")
        return result

    def list_tools(self) -> list[dict[str, Any]]:
        result = self.request("tools/list", {})
        tools = result.get("tools", [])
        return tools if isinstance(tools, list) else []

    def call_tool(self, name: str, arguments: dict[str, Any], *, timeout: float | None = None) -> dict[str, Any]:
        result = self.request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout)
        text = mcp_result_text(result)
        if result.get("isError"):
            raise McpError(f"MCP tool {name} failed: {text[:1000]}")
        return result

    def close(self) -> None:
        proc = self._proc
        if proc is None:
            return
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except Exception:
            pass
        if proc.poll() is None:
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
        for stream in (proc.stdout, proc.stderr):
            try:
                if stream:
                    stream.close()
            except Exception:
                pass

    def stderr_lines(self) -> list[str]:
        return list(self._stderr_tail)

    def noise_lines(self) -> list[str]:
        return list(self._protocol_noise)


def mcp_result_text(result: dict[str, Any]) -> str:
    parts: list[str] = []
    for item in result.get("content", []) or []:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(str(item.get("text", "")))
    if parts:
        return "\n".join(parts)
    structured = result.get("structuredContent")
    if structured is not None:
        return json.dumps(structured, ensure_ascii=False)
    return ""
