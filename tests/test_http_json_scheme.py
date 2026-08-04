"""Regression tests for JsonHttpClient URL scheme validation (sec-07)."""

from __future__ import annotations

import pytest

from edc_translation.http_json import JsonHttpClient, JsonHttpError


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.invalid/resource",
        "data:text/plain,hello",
        "gopher://example.invalid/1",
    ],
)
def test_send_rejects_non_http_schemes(url: str) -> None:
    client = JsonHttpClient()
    with pytest.raises(JsonHttpError, match="must use http or https"):
        client.get_json(url)


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_send_allows_http_schemes_through_to_transport(scheme: str) -> None:
    # An unroutable port means the scheme check passes and the request reaches
    # the transport layer, which then surfaces a transport-level JsonHttpError
    # rather than the scheme-validation error.
    client = JsonHttpClient(timeout_seconds=0.1)
    with pytest.raises(JsonHttpError) as excinfo:
        client.get_json(f"{scheme}://127.0.0.1:0/x")
    assert "must use http or https" not in str(excinfo.value)
