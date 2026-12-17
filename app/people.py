"""Which User steps are members and which are pending invitations, read from the mappings.

A User step is an invitation step when its ``status`` mapping can only produce ``invited`` (a
constant, or a value map whose every target is ``invited``). Every other User step is a member
step. The count rule compares the expected count with members only.
"""

from typing import Any

from schema import UserStatus


def _only_invited(transform: Any) -> bool:
    if not isinstance(transform, dict):
        return False
    if "const" in transform:
        return transform["const"] == UserStatus.invited
    if "map" in transform:
        return set(transform["map"].values()) == {UserStatus.invited.value}
    return False


def user_steps(profile: dict[str, Any]) -> list[str]:
    """User steps in the profile's step order."""
    mapped = {r["step"] for r in profile["mappings"].get("User", [])}
    return [s["id"] for s in profile["steps"] if s["id"] in mapped]


def invitation_steps(profile: dict[str, Any]) -> list[str]:
    status = {
        r["step"]: r["transform"]
        for r in profile["mappings"].get("User", [])
        if r["target"] == "status"
    }
    return [s for s in user_steps(profile) if _only_invited(status.get(s))]


def member_steps(profile: dict[str, Any]) -> list[str]:
    invites = set(invitation_steps(profile))
    return [s for s in user_steps(profile) if s not in invites]


def mapping(profile: dict[str, Any], step: str, target: str) -> dict[str, Any] | None:
    return next(
        (
            r
            for r in profile["mappings"].get("User", [])
            if r["step"] == step and r["target"] == target
        ),
        None,
    )
