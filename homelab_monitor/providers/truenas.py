"""Read-only TrueNAS JSON-RPC client over its WebSocket API."""

from __future__ import annotations

import asyncio
import json
import ssl
from typing import Any

import websockets
from websockets.exceptions import WebSocketException


class TruenasError(RuntimeError):
    """Base error for TrueNAS communication failures."""


class TruenasAuthenticationError(TruenasError):
    """The TrueNAS API key was rejected."""


class TruenasApiError(TruenasError):
    """TrueNAS returned an RPC error or malformed response."""


class TruenasProvider:
    _METHODS = ("pool.query", "disk.query", "pool.scrub.query", "alert.list")

    def __init__(
        self,
        base_url: str,
        api_key: str,
        verify_tls: bool = True,
        timeout_seconds: float = 15,
    ) -> None:
        self._base_url = base_url
        self._api_key = api_key
        self._verify_tls = verify_tls
        self._timeout_seconds = timeout_seconds

    async def snapshot(self) -> dict[str, Any]:
        """Authenticate once, query all monitoring methods, and close the socket."""
        ssl_context = None
        if self._base_url.startswith("wss://"):
            ssl_context = ssl.create_default_context() if self._verify_tls else ssl._create_unverified_context()

        try:
            async with asyncio.timeout(self._timeout_seconds):
                async with websockets.connect(
                    self._base_url,
                    ssl=ssl_context,
                    open_timeout=self._timeout_seconds,
                    close_timeout=3,
                ) as websocket:
                    request_id = 0

                    async def call(method: str, params: list[Any]) -> Any:
                        nonlocal request_id
                        request_id += 1
                        await websocket.send(
                            json.dumps(
                                {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
                            )
                        )
                        while True:
                            response = await asyncio.wait_for(websocket.recv(), timeout=self._timeout_seconds)
                            try:
                                message = json.loads(response)
                            except (TypeError, json.JSONDecodeError) as exc:
                                raise TruenasApiError("TrueNAS returned invalid JSON-RPC data.") from exc
                            if not isinstance(message, dict):
                                raise TruenasApiError("TrueNAS returned an invalid JSON-RPC response.")
                            if message.get("id") != request_id:
                                continue
                            if message.get("jsonrpc") != "2.0":
                                raise TruenasApiError("TrueNAS returned an unsupported JSON-RPC version.")
                            error = message.get("error")
                            if error is not None:
                                if isinstance(error, dict):
                                    detail = str(error.get("message", "RPC request failed"))
                                    code = error.get("code")
                                else:
                                    detail, code = "RPC request failed", None
                                if self._api_key:
                                    detail = detail.replace(self._api_key, "[redacted]")
                                error_type = TruenasAuthenticationError if method == "auth.login_with_api_key" else TruenasApiError
                                raise error_type(f"TrueNAS {method} failed (code {code}): {detail}")
                            if "result" not in message:
                                raise TruenasApiError("TrueNAS JSON-RPC response had no result.")
                            return message["result"]

                    authenticated = await call("auth.login_with_api_key", [self._api_key])
                    if authenticated is not True:
                        raise TruenasAuthenticationError("TrueNAS rejected the API key.")

                    results = {}
                    for method in self._METHODS:
                        params = [] if method == "alert.list" else [[], {}]
                        results[method] = await call(method, params)
                    return {
                        "pools": _as_list(results["pool.query"]),
                        "disks": _as_list(results["disk.query"]),
                        "scrubs": _as_list(results["pool.scrub.query"]),
                        "alerts": _as_list(results["alert.list"]),
                    }
        except TruenasError:
            raise
        except TimeoutError as exc:
            raise TruenasError(f"TrueNAS request timed out after {self._timeout_seconds:g} seconds.") from exc
        except (OSError, WebSocketException) as exc:
            raise TruenasError("TrueNAS WebSocket connection failed.") from exc


def _as_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise TruenasApiError("TrueNAS returned an unexpected collection format.")
    return [item for item in value if isinstance(item, dict)]
