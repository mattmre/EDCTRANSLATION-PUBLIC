"""Shared, fail-closed parsing for the HTTP Authorization credential channel."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


_BEARER_PATTERN = re.compile(r"^Bearer[ \t]+([^ \t,]+)[ \t]*$", re.IGNORECASE)
# Cap credential size before HMAC/RS256 crypto (DoS amplification defense).
MAX_BEARER_TOKEN_CHARS = 8192


class HeaderCollection(Protocol):
    def getlist(self, key: str) -> list[str]: ...


class AuthorizationState(str, Enum):
    ABSENT = "absent"
    BEARER = "bearer"
    MALFORMED = "malformed"


@dataclass(frozen=True)
class AuthorizationSelection:
    state: AuthorizationState
    token: str | None = None


def parse_authorization(headers: HeaderCollection) -> AuthorizationSelection:
    """Classify Authorization without ever collapsing duplicates or falling back."""

    values = headers.getlist("authorization")
    if not values:
        return AuthorizationSelection(AuthorizationState.ABSENT)
    if len(values) != 1:
        return AuthorizationSelection(AuthorizationState.MALFORMED)
    match = _BEARER_PATTERN.fullmatch(values[0])
    if match is None:
        return AuthorizationSelection(AuthorizationState.MALFORMED)
    token = match.group(1)
    if len(token) > MAX_BEARER_TOKEN_CHARS:
        return AuthorizationSelection(AuthorizationState.MALFORMED)
    return AuthorizationSelection(AuthorizationState.BEARER, token)
