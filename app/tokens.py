"""Per-job vendor tokens, held in process memory only. Never written anywhere, never returned."""

import re
import threading

_FORMAT = re.compile(r"[\x21-\x7e]{8,4096}")  # printable ASCII, no whitespace


class InvalidTokenFormat(ValueError):
    """Empty, too short or long, or contains whitespace or control characters."""


class _Secret:
    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def __repr__(self) -> str:
        return "_Secret(***)"

    def reveal(self) -> str:
        return self._value


class TokenStore:
    def __init__(self) -> None:
        self._tokens: dict[str, _Secret] = {}
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return f"TokenStore(jobs={len(self._tokens)})"

    @staticmethod
    def validate(token: str) -> None:
        if not isinstance(token, str) or not _FORMAT.fullmatch(token):
            raise InvalidTokenFormat("the token is empty or malformed")

    def put(self, job_id: str, token: str) -> None:
        self.validate(token)
        with self._lock:
            self._tokens[job_id] = _Secret(token)

    def get(self, job_id: str) -> str | None:
        with self._lock:
            secret = self._tokens.get(job_id)
        return secret.reveal() if secret else None

    def drop(self, job_id: str) -> None:
        with self._lock:
            self._tokens.pop(job_id, None)
