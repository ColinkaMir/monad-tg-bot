from dataclasses import dataclass
from time import perf_counter
from typing import Any

import httpx

from app.core.config import get_settings


@dataclass(slots=True)
class RpcResult:
    method: str
    latency_ms: int
    result: Any


class MonadRpcClient:
    def __init__(self, rpc_url: str | None = None) -> None:
        settings = get_settings()
        self.rpc_url = rpc_url or settings.reference_rpc_url
        self.timeout = settings.rpc_timeout_seconds

    async def call(self, method: str, params: list[Any] | None = None) -> RpcResult:
        if not self.rpc_url:
            raise ValueError("RPC URL is not configured")

        started = perf_counter()
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(self.rpc_url, json=payload)
            response.raise_for_status()
            data = response.json()
        if "error" in data:
            raise ValueError(f"RPC error for {method}: {data['error']}")
        latency_ms = int((perf_counter() - started) * 1000)
        return RpcResult(method=method, latency_ms=latency_ms, result=data.get("result"))

    async def eth_call(
        self,
        to: str,
        data: str,
        block: str = "latest",
    ) -> RpcResult:
        return await self.call("eth_call", [{"to": to, "data": data}, block])
