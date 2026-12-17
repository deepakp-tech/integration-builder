"""Runtime HTTP client: GET only. In the sandbox the base URL is the proxy, which adds auth."""

from typing import Any

import httpx


class Client:
    def __init__(
        self,
        base_url: str,
        transport: httpx.BaseTransport | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._http = httpx.Client(transport=transport, headers=headers or {}, timeout=timeout)

    def get(self, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        return self._http.get(url, params=params)
