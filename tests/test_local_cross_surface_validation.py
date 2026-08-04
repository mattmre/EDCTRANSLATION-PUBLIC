from __future__ import annotations

import pytest

from scripts.local_cross_surface_validation import (
    _kubernetes_name,
    _local_url,
    build_parser,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:28080",
        "http://example.com:28080",
        "http://user:secret@127.0.0.1:28080",
        "http://127.0.0.1:28080?token=secret",
    ],
)
def test_cross_surface_validation_rejects_nonlocal_or_sensitive_urls(url: str) -> None:
    with pytest.raises(ValueError):
        _local_url(url, label="test URL")


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1:28080", "http://localhost:28080/", "http://[::1]:28080"],
)
def test_cross_surface_validation_accepts_loopback_http(url: str) -> None:
    assert _local_url(url, label="test URL").startswith("http://")


def test_cross_surface_validation_defaults_are_loopback_only() -> None:
    args = build_parser().parse_args(
        ["--deployment-ref", "edc-translation:local-0123456789ab"]
    )

    assert _local_url(args.api_url, label="--api-url") == "http://127.0.0.1:28080"
    assert _local_url(args.mcp_url, label="--mcp-url") == "http://127.0.0.1:28081"
    assert args.kube_namespace == "edc-v1-validation"
    assert args.helm_release == "edc-v1-validation"


@pytest.mark.parametrize("value", ["UPPER", "-leading", "trailing-", "with/slash"])
def test_cross_surface_validation_rejects_invalid_kubernetes_names(value: str) -> None:
    with pytest.raises(ValueError):
        _kubernetes_name(value, label="test name")
