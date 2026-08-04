"""Shared pytest fixtures for EDC_TRANSLATION tests."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _reset_auth_attempt_limiter() -> None:
    """Keep failed-auth budgets isolated across tests (shared TestClient host)."""

    from edc_translation import auth_middleware

    auth_middleware._AUTH_ATTEMPT_LIMITER.reset()
    yield
    auth_middleware._AUTH_ATTEMPT_LIMITER.reset()
