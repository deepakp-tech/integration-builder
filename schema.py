"""Standard schema every connector maps into (PRD: Standard schema).

Timestamps are timezone-aware and stored in UTC; timezone-less input is rejected.
Unknown is never treated as "no" or "inactive": unknown values stay ``unknown`` or ``None``.
"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must include a timezone offset")
    return value.astimezone(UTC)


def stable_id(raw: str) -> str:
    """Return the last segment of a URI-style ID (``/`` or ``:`` separated); plain IDs unchanged."""
    trimmed = raw.strip().rstrip("/")
    for sep in ("/", ":"):
        if sep in trimmed:
            trimmed = trimmed.rsplit(sep, 1)[1]
    if not trimmed:
        raise ValueError(f"cannot derive a stable ID from {raw!r}")
    return trimmed


def _lower_email(value: str) -> str:
    return value.strip().lower()


UtcDatetime = Annotated[datetime, AfterValidator(_to_utc)]
StableId = Annotated[str, AfterValidator(stable_id)]
Email = Annotated[str, BeforeValidator(lambda v: _lower_email(v) if isinstance(v, str) else v)]


class UserStatus(StrEnum):
    active = "active"
    invited = "invited"
    suspended = "suspended"
    deactivated = "deactivated"
    unknown = "unknown"


class Role(StrEnum):
    admin = "admin"
    member = "member"
    guest = "guest"
    unknown = "unknown"


class Coverage(StrEnum):
    full = "full"
    partial = "partial"


class TokenRole(StrEnum):
    admin = "admin"
    user = "user"


class EntityResult(StrEnum):
    verified = "verified"
    unverified = "unverified"  # 200 but empty: not the same as zero
    forbidden = "forbidden"  # 403
    failed = "failed"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Provenance(_Model):
    endpoint: str
    fetched_at: UtcDatetime
    connector_version: str


class User(_Model):
    tenant_id: str
    app_id: str
    source_user_id: StableId
    email: Email | None
    display_name: str | None = None
    status: UserStatus
    role_raw: str | None = None
    role: Role
    license_raw: str | None = None
    license_tier: str | None = None
    created_at: UtcDatetime | None = None
    last_active_at: UtcDatetime | None = None  # None = unknown, never "inactive"
    raw: dict[str, Any]
    provenance: Provenance


class UsageMetric(_Model):
    user_ref: StableId
    metric: str
    value: float = Field(ge=0)
    period_start: UtcDatetime
    period_end: UtcDatetime
    is_proxy: bool


class AppCapabilities(_Model):
    app_id: str
    has_last_active: bool
    usage_is_proxy: bool
    coverage: Coverage


class RunMetadata(_Model):
    app_id: str
    connector_version: str
    token_role: TokenRole
    coverage: Coverage
    entity_results: dict[str, EntityResult]
