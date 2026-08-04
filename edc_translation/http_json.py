"""Small JSON HTTP helper used by optional live provider adapters."""

from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


_NO_REDIRECT_OPENER = build_opener(_RejectRedirects())


def open_http_no_redirect(request: Request | str, *, timeout: float) -> Any:
    """Open one HTTP request while rejecting every redirect response."""

    return _NO_REDIRECT_OPENER.open(request, timeout=timeout)


class JsonHttpError(RuntimeError):
    """Raised for HTTP transport failures without exposing secret values."""


class JsonHttpClient:
    def __init__(self, *, timeout_seconds: float = 20) -> None:
        self.timeout_seconds = timeout_seconds

    def get_json(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        request = Request(url, headers=headers or {}, method="GET")
        return self._send(request)

    def post_json(
        self,
        url: str,
        payload: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        request_headers = {"content-type": "application/json"}
        request_headers.update(headers or {})
        request = Request(url, data=body, headers=request_headers, method="POST")
        return self._send(request)

    def _send(self, request: Request) -> dict[str, Any]:
        if urlparse(request.full_url).scheme not in {"http", "https"}:
            raise JsonHttpError("provider endpoint must use http or https")
        try:
            with open_http_no_redirect(
                request, timeout=self.timeout_seconds
            ) as response:
                raw = response.read().decode("utf-8")
        except HTTPError as exc:
            raise JsonHttpError(f"HTTP {exc.code} from provider endpoint") from exc
        except URLError as exc:
            raise JsonHttpError("provider endpoint is unreachable") from exc
        except TimeoutError as exc:
            raise JsonHttpError("provider endpoint timed out") from exc

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise JsonHttpError("provider endpoint returned non-JSON response") from exc
        if not isinstance(payload, dict):
            raise JsonHttpError("provider endpoint returned non-object JSON")
        return payload
