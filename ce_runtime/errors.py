"""Runtime errors and the error ladder (401, 403, 429, 5xx/timeout, unparseable, breaker).

Time is injected: ``with_ladder`` takes ``clock`` and ``sleep`` so tests never really sleep.
"""

import math
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx


class CERuntimeError(Exception):
    status: int | None = None

    def __init__(self, message: str = "", *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.retries = 0
        self.checkpoint: Any = None  # set by steps.run when the run stops


class AuthError(CERuntimeError):
    """401: the token was rejected. Never retried."""


class ForbiddenError(CERuntimeError):
    """403: the token lacks permission. Never retried."""

    def __init__(self, required_scopes: list[str]) -> None:
        super().__init__(f"forbidden; required scopes: {required_scopes}", status=403)
        self.required_scopes = required_scopes


class HttpError(CERuntimeError):
    """Another 4xx. Not retried."""


class RateLimitError(CERuntimeError):
    """Still rate limited after the maximum retries."""


class UpstreamError(CERuntimeError):
    """5xx or timeout after the maximum retries; the breaker is now open."""


class BreakerOpenError(CERuntimeError):
    """The breaker opened earlier in this run; no further requests are sent."""


class UnparseableResponseError(CERuntimeError):
    """The response body was not JSON after the maximum retries."""


class ForeignHostError(CERuntimeError):
    """A next-page URL points at a host other than the confirmed vendor host."""


class RepeatedCursorError(CERuntimeError):
    """A next-page cursor came back a second time: paging would loop."""


class MissingBindingError(CERuntimeError):
    """A step needs a bound value that no earlier step produced."""


@dataclass
class Breaker:
    open: bool = False


# Read only when the plan names no header of its own. Retry-After is the HTTP standard; the others
# are the common "seconds or epoch until reset" and "requests allowed" headers.
RESET_HEADERS = ("Retry-After", "X-RateLimit-Reset", "RateLimit-Reset")
LIMIT_HEADERS = ("X-RateLimit-Limit", "RateLimit-Limit")


def _number(resp: httpx.Response, names: tuple[str, ...]) -> float | None:
    """The first of these headers that holds a finite number."""
    for name in names:
        try:
            value = float(resp.headers.get(name, ""))
        except ValueError:
            continue
        if math.isfinite(value):
            return value
    return None


@dataclass
class RateState:
    """Keeps request use within ``budget_fraction`` of the vendor's header limit."""

    limit_header: str | None
    reset_header: str | None
    budget_fraction: float
    used: int = 0
    limit: int | None = None
    reset_at: float | None = None

    @property
    def budget(self) -> int | None:
        if not self.limit:
            return None
        return max(1, math.floor(self.limit * self.budget_fraction))

    def seconds_until_reset(self, resp: httpx.Response, now: float) -> float | None:
        value = _number(resp, (self.reset_header,) if self.reset_header else RESET_HEADERS)
        if value is None:
            return None
        if value > 1e9:  # an epoch timestamp rather than a delay
            value -= now
        return max(0.0, value)

    def before(self, clock: Callable[[], float], sleep: Callable[[float], None]) -> None:
        now = clock()
        if self.reset_at is not None and now >= self.reset_at:
            self.used, self.reset_at = 0, None
        budget = self.budget
        if budget is not None and self.reset_at is not None and self.used >= budget:
            sleep(self.reset_at - now)
            self.used, self.reset_at = 0, None

    def after(self, resp: httpx.Response, clock: Callable[[], float]) -> None:
        self.used += 1
        limit = _number(resp, (self.limit_header,) if self.limit_header else LIMIT_HEADERS)
        if limit is not None:
            self.limit = int(limit)
        now = clock()
        wait = self.seconds_until_reset(resp, now)
        if wait is not None:
            self.reset_at = now + wait


@dataclass
class LadderResult:
    response: httpx.Response
    body: Any
    retries: int = field(default=0)


def with_ladder(
    send: Callable[[], httpx.Response],
    *,
    rate: RateState,
    breaker: Breaker,
    required_scopes: list[str],
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    rng: random.Random | None = None,
    max_retries: int = 4,
    max_parse_retries: int = 2,
    backoff_base: float = 1.0,
) -> LadderResult:
    rng = rng or random.Random()
    retries = transient = parse_failures = 0

    def fail(err: CERuntimeError) -> CERuntimeError:
        err.retries = retries
        return err

    def backoff() -> float:
        return backoff_base * 2**transient + rng.uniform(0, backoff_base)

    if breaker.open:
        raise fail(BreakerOpenError("breaker open"))
    while True:
        rate.before(clock, sleep)
        try:
            resp: httpx.Response | None = send()
        except (httpx.TimeoutException, httpx.TransportError):
            resp = None
        if resp is not None:
            rate.after(resp, clock)
        status = resp.status_code if resp is not None else None

        if resp is None or status >= 500:
            if transient >= max_retries:
                breaker.open = True
                raise fail(UpstreamError("upstream failed after retries", status=status))
            sleep(backoff())
            transient += 1
            retries += 1
            continue
        if status == 401:
            raise fail(AuthError("token rejected", status=401))
        if status == 403:
            raise fail(ForbiddenError(required_scopes))
        if status == 429:
            if transient >= max_retries:
                raise fail(RateLimitError("still rate limited", status=429))
            wait = rate.seconds_until_reset(resp, clock())
            sleep(wait if wait is not None else backoff())
            rate.used, rate.reset_at = 0, None
            transient += 1
            retries += 1
            continue
        if status >= 400:
            raise fail(HttpError(f"HTTP {status}", status=status))
        try:
            body = resp.json()
        except ValueError:
            if parse_failures >= max_parse_retries:
                raise fail(
                    UnparseableResponseError("response is not JSON", status=status)
                ) from None
            parse_failures += 1
            retries += 1
            continue
        return LadderResult(resp, body, retries)
