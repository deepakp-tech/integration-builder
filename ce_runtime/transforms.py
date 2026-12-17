"""Declarative mapping transforms (the enum and structured forms in builder/profile_schema.json)."""

from datetime import UTC, datetime
from typing import Any

from schema import stable_id


class TransformError(ValueError):
    """The value cannot be transformed: the record is schema-invalid."""


def _datetime(value: Any) -> datetime:
    if not isinstance(value, str):
        raise TransformError("timestamp is not a string")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise TransformError("timestamp not ISO 8601") from None
    if dt.tzinfo is None:
        raise TransformError("timestamp has no timezone")
    return dt.astimezone(UTC)


def _str(value: Any) -> str:
    if not isinstance(value, str):
        raise TransformError(f"expected a string, got {type(value).__name__}")
    return value


def apply(transform: str | dict[str, Any], value: Any) -> Any:
    if isinstance(transform, dict):
        if "const" in transform:
            return transform["const"]
        if "map" in transform:
            table = transform["map"]
            if value is not None and str(value) in table:
                return table[str(value)]
            if "default" in transform:
                return transform["default"]
            raise TransformError("value not in map and no default")
        return value if value is not None else transform["default"]
    if value is None:
        return None
    match transform:
        case "identity":
            return value
        case "lowercase":
            return _str(value).strip().lower()
        case "stable_id":
            try:
                return stable_id(_str(value))
            except ValueError as e:
                raise TransformError(str(e)) from None
        case "parse_datetime_utc":
            return _datetime(value)
        case "day_start_utc":
            return _datetime(value).replace(hour=0, minute=0, second=0, microsecond=0)
        case "to_int" | "to_float":
            try:
                return int(value) if transform == "to_int" else float(value)
            except (TypeError, ValueError):
                raise TransformError(f"cannot convert to {transform[3:]}") from None
        case "to_bool":
            if isinstance(value, bool):
                return value
            raise TransformError("not a boolean")
    raise TransformError(f"unknown or aggregate transform {transform!r}")
