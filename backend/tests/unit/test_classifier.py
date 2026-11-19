from __future__ import annotations

import socket
import ssl

import httpx
import pytest

from observatory.catalog.schema import CheckAssertions, CheckSpec
from observatory.domain.enums import CheckOutcome, ComponentCategory
from observatory.monitoring.classifier import classify_exception, classify_response

Out = CheckOutcome


def spec(**assertions: object) -> CheckSpec:
    return CheckSpec(
        id="steam.web-api",
        platform_id="steam",
        category=ComponentCategory.API,
        url="https://api.steampowered.com/",
        method="GET",
        expected_statuses=(200,),
        follow_redirects=True,
        timeout_seconds=5,
        interval_seconds=60,
        assertions=CheckAssertions.model_validate(assertions),
    )


def wrapped(outer: Exception, cause: BaseException) -> Exception:
    outer.__cause__ = cause
    return outer


@pytest.mark.parametrize(
    ("exc", "outcome", "error_type"),
    [
        (httpx.ConnectTimeout("timed out"), Out.TIMEOUT, "connect_timeout"),
        (httpx.ReadTimeout("timed out"), Out.TIMEOUT, "read_timeout"),
        (TimeoutError(), Out.TIMEOUT, "total_timeout"),
        (socket.gaierror(11001, "getaddrinfo failed"), Out.DNS_ERROR, "dns_resolution_failed"),
        (
            wrapped(httpx.ConnectError("name resolution"), socket.gaierror(-2, "Name unknown")),
            Out.DNS_ERROR,
            "dns_resolution_failed",
        ),
        (
            httpx.ConnectError(
                "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed "
                "certificate in certificate chain (_ssl.c:1081)"
            ),
            Out.UNTRUSTED_CERTIFICATE,
            "tls_untrusted_chain",
        ),
        (
            httpx.ConnectError(
                "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has "
                "expired (_ssl.c:1006)"
            ),
            Out.TLS_ERROR,
            "tls_certificate_expired",
        ),
        (
            httpx.ConnectError(
                "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: Hostname mismatch"
            ),
            Out.TLS_ERROR,
            "tls_hostname_mismatch",
        ),
        (
            wrapped(httpx.ConnectError("handshake"), ssl.SSLError(1, "[SSL] wrong version")),
            Out.TLS_ERROR,
            "tls_handshake_failed",
        ),
        (httpx.ConnectError("[WinError 10061] connection refused"), Out.CONNECTION_ERROR, None),
        (httpx.ReadError("connection reset"), Out.CONNECTION_ERROR, "connection_interrupted"),
        (httpx.RemoteProtocolError("malformed"), Out.PROTOCOL_ERROR, "protocol_error"),
        (httpx.ProxyError("proxy down"), Out.PROBE_ERROR, "proxy_error"),
        (ValueError("bug"), Out.PROBE_ERROR, "unexpected_error"),
    ],
)
def test_exceptions(exc: BaseException, outcome: CheckOutcome, error_type: str | None) -> None:
    result = classify_exception(exc)
    assert result.outcome is outcome
    if error_type:
        assert result.error_type == error_type


def test_untrusted_chain_is_inconclusive_and_explained() -> None:
    result = classify_exception(
        httpx.ConnectError("certificate verify failed: unable to get local issuer certificate")
    )
    assert result.outcome.is_inconclusive
    assert result.message is not None
    assert "TLS inspection" in result.message


@pytest.mark.parametrize(
    ("status", "headers", "outcome"),
    [
        (200, {}, Out.SUCCESS),
        (503, {}, Out.HTTP_ERROR),
        (404, {}, Out.HTTP_ERROR),
        (403, {}, Out.BLOCKED),
        (451, {}, Out.BLOCKED),
        (429, {}, Out.RATE_LIMITED),
        (407, {}, Out.PROBE_ERROR),
        (403, {"cf-mitigated": "challenge"}, Out.BLOCKED),
    ],
)
def test_responses(status: int, headers: dict[str, str], outcome: CheckOutcome) -> None:
    assert (
        classify_response(status, headers, b"{}", truncated=False, spec=spec()).outcome is outcome
    )


def test_blocked_and_rate_limited_are_not_failures() -> None:
    assert Out.BLOCKED.is_inconclusive
    assert Out.RATE_LIMITED.is_inconclusive
    assert Out.HTTP_ERROR.is_failure


@pytest.mark.parametrize(
    ("body", "truncated", "outcome", "error_type"),
    [
        (b'{"servertime": 1}', False, Out.SUCCESS, None),
        (b'{"other": 1}', False, Out.CONTENT_MISMATCH, "json_assertion_failed"),
        (b"[1, 2]", False, Out.CONTENT_MISMATCH, "json_assertion_failed"),
        (b"<html>", False, Out.CONTENT_MISMATCH, "invalid_json"),
        (b'{"servertime": 1', True, Out.CONTENT_MISMATCH, "body_too_large"),
    ],
)
def test_json_assertions(
    body: bytes, truncated: bool, outcome: CheckOutcome, error_type: str | None
) -> None:
    result = classify_response(
        200, {}, body, truncated=truncated, spec=spec(json_keys=("servertime",))
    )
    assert (result.outcome, result.error_type) == (outcome, error_type)


def test_body_assertion() -> None:
    check = spec(body_contains="Steam")
    assert (
        classify_response(200, {}, b"<title>Steam</title>", truncated=False, spec=check).outcome
        is Out.SUCCESS
    )
    assert (
        classify_response(200, {}, b"<title>Oops</title>", truncated=False, spec=check).outcome
        is Out.CONTENT_MISMATCH
    )
