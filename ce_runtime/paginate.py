"""Cursor paging (cursor_next_url): next-page host check and rewrite onto the client base."""

import random
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from ce_runtime.client import Client
from ce_runtime.errors import (
    Breaker,
    CERuntimeError,
    ForeignHostError,
    RateState,
    RepeatedCursorError,
    with_ladder,
)
from ce_runtime.jsonpath import find
from ce_runtime.log import log_request


def rewrite_next(url: str, vendor_base: str, client_base: str) -> str:
    """Move a vendor next-page URL onto the client base, keeping path and query.

    Only the exact scheme, host and port of ``vendor_base`` are accepted.
    """
    v, u = urlsplit(vendor_base), urlsplit(url)
    if u.scheme.lower() != v.scheme.lower() or u.netloc.lower() != v.netloc.lower():
        raise ForeignHostError("next page is not on the confirmed host")
    prefix = v.path.rstrip("/")
    if prefix and not (u.path == prefix or u.path.startswith(prefix + "/")):
        raise ForeignHostError("next page is outside the confirmed base path")
    rest = u.path[len(prefix) :]
    return client_base.rstrip("/") + rest + (f"?{u.query}" if u.query else "")


@dataclass
class Page:
    body: Any
    next_cursor: str | None  # host-free path + query, or None on the last page


def paginate(
    client: Client,
    url: str,
    params: dict[str, Any] | None,
    *,
    run_id: str,
    step_id: str,
    endpoint: str,
    vendor_base: str,
    next_path: str | None,
    required_scopes: list[str],
    rate: RateState,
    breaker: Breaker,
    count_records: Callable[[Any], int],
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    rng: random.Random | None = None,
) -> Iterator[Page]:
    seen = {url}
    while True:
        start = clock()
        try:
            res = with_ladder(
                lambda u=url, p=params: client.get(u, p),
                rate=rate,
                breaker=breaker,
                required_scopes=required_scopes,
                clock=clock,
                sleep=sleep,
                rng=rng,
            )
        except CERuntimeError as e:
            log_request(
                run_id=run_id,
                step=step_id,
                endpoint=endpoint,
                status=e.status,
                records=0,
                retries=e.retries,
                duration_ms=_ms(clock, start),
            )
            raise
        log_request(
            run_id=run_id,
            step=step_id,
            endpoint=endpoint,
            status=res.response.status_code,
            records=count_records(res.body),
            retries=res.retries,
            duration_ms=_ms(clock, start),
        )
        cursor = None
        if next_path:
            values = find(res.body, next_path)
            raw = values[0] if values else None
            if raw:
                full = rewrite_next(str(raw), vendor_base, client.base_url)
                if full in seen:
                    raise RepeatedCursorError("next page repeats an earlier cursor")
                seen.add(full)
                cursor = full[len(client.base_url) :]
        yield Page(res.body, cursor)
        if cursor is None:
            return
        url, params = client.base_url + cursor, None


def _ms(clock: Callable[[], float], start: float) -> int:
    return int((clock() - start) * 1000)
