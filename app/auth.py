"""Sign-in and customer separation for the prototype.

Each account belongs to one customer (``tenant_id``). Passwords come from the environment only; an
account whose password is missing or too short can't sign in, so nothing is open by default.
Sessions live in process memory, like vendor tokens: a restart signs everyone out. Production
replaces this with the customer's own single sign-on.

``DEMO_ACCESS=true`` lets anyone start a session as one of these invented people without a password.
It is off by default and changes nothing about what a session may see.
"""

import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

log = logging.getLogger("app.auth")

COOKIE = "session"
SESSION_SECONDS = 8 * 60 * 60
MIN_PASSWORD = 12
MAX_FAILURES, FAILURE_WINDOW = 10, 300  # per account


@dataclass(frozen=True)
class Account:
    email: str
    name: str
    title: str
    tenant_id: str
    tenant_name: str
    role: Literal["admin", "employee"]
    person_id: str | None = None  # the sample person this account is, for "My usage"

    def public(self) -> dict[str, str | None]:
        return {
            "name": self.name,
            "email": self.email,
            "title": self.title,
            "tenant_id": self.tenant_id,
            "tenant_name": self.tenant_name,
            "role": self.role,
            "person_id": self.person_id,
        }


# Invented people and customers. The variable holds that account's password.
ACCOUNTS: dict[str, Account] = {
    "NORTHWIND_PASSWORD": Account(
        "priya@northwind.example", "Priya Sharma", "IT admin", "northwind", "Northwind", "admin"
    ),
    "MEI_PASSWORD": Account(
        "mei@example.com",
        "Mei Lin",
        "Product designer",
        "northwind",
        "Northwind",
        "employee",
        person_id="mei",
    ),
    "ALDER_PASSWORD": Account(
        "tom@alderhealth.example",
        "Tom Reyes",
        "SaaS operations",
        "alder-health",
        "Alder Health",
        "admin",
    ),
}
DEMO_ACCOUNTS = {
    "priya": ACCOUNTS["NORTHWIND_PASSWORD"],
    "mei": ACCOUNTS["MEI_PASSWORD"],
    "tom": ACCOUNTS["ALDER_PASSWORD"],
}


class TooManyAttempts(Exception):
    pass


def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


class Auth:
    def __init__(
        self,
        accounts: list[tuple[Account, str]],
        clock: Callable[[], float] = time.monotonic,
        demo: bool = False,
    ) -> None:
        self.demo = demo
        self._accounts = {a.email: (a, _digest(password)) for a, password in accounts}
        self._sessions: dict[bytes, tuple[Account, float]] = {}
        self._failures: dict[str, list[float]] = {}
        self._clock = clock
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls) -> "Auth":
        ready = []
        for variable, account in ACCOUNTS.items():
            password = os.environ.get(variable, "").strip()
            if len(password) >= MIN_PASSWORD:
                ready.append((account, password))
            else:
                log.warning(
                    "%s is missing or under %d characters: %s can't sign in",
                    variable,
                    MIN_PASSWORD,
                    account.email,
                )
        return cls(ready, demo=os.environ.get("DEMO_ACCESS") == "true")

    def sign_in(self, email: str, password: str) -> tuple[str, Account] | None:
        """A new session id and its account, or None when the details are wrong."""
        email, now = email.strip().lower(), self._clock()
        account, expected = self._accounts.get(email, (None, _digest(secrets.token_hex())))
        with self._lock:
            recent = [t for t in self._failures.get(email, []) if now - t < FAILURE_WINDOW]
            if len(recent) >= MAX_FAILURES:
                raise TooManyAttempts
            if not hmac.compare_digest(_digest(password), expected) or account is None:
                if account is not None:  # unknown addresses aren't stored
                    self._failures[email] = [*recent, now]
                return None
            self._failures.pop(email, None)
            return self._start(account, now), account

    def demo_sign_in(self, name: str) -> tuple[str, Account] | None:
        """A normal session without a password; None when demo access is off or no such account."""
        account = DEMO_ACCOUNTS.get(name)
        if not self.demo or account is None:
            return None
        with self._lock:
            return self._start(account, self._clock()), account

    def _start(self, account: Account, now: float) -> str:
        """Store a new session and return its id. The caller holds the lock."""
        self._sessions = {k: v for k, v in self._sessions.items() if v[1] > now}
        session = secrets.token_urlsafe(32)
        self._sessions[_digest(session)] = (account, now + SESSION_SECONDS)
        return session

    def account(self, session: str | None) -> Account | None:
        if not session:
            return None
        with self._lock:
            found = self._sessions.get(_digest(session))
        return found[0] if found and found[1] > self._clock() else None

    def sign_out(self, session: str | None) -> None:
        if session:
            with self._lock:
                self._sessions.pop(_digest(session), None)
