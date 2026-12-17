"""Runtime HTTP client: GET only. Vendor traffic goes through the egress guard, which adds auth."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from ce_runtime.egress import EgressTransport


class Client:
    def __init__(
        self,
        base_url: str,
        transport: httpx.BaseTransport | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.transport = transport
        self.egress: EgressTransport | None = (
            transport if isinstance(transport, EgressTransport) else None
        )
        self._http = httpx.Client(
            transport=transport, headers=headers or {}, timeout=timeout, follow_redirects=False
        )

    @classmethod
    def for_vendor(
        cls,
        base_url: str,
        *,
        token: str | None = None,
        mode: str = "live",
        recordings_dir: str | Path | None = None,
        inner: httpx.BaseTransport | None = None,
        scrub: Callable[[Any], Any] | None = None,
        scrub_request: Callable[[str], str] | None = None,
        timeout: float = 30.0,
    ) -> "Client":
        """A client whose every request passes the egress guard for ``base_url``."""
        egress = EgressTransport(
            base_url,
            token=token,
            mode=mode,
            recordings_dir=recordings_dir,
            inner=inner,
            scrub=scrub,
            scrub_request=scrub_request,
        )
        return cls(base_url, transport=egress, timeout=timeout)

    def get(self, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        return self._http.get(url, params=params)
