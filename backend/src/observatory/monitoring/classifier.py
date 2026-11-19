"""Map raw HTTP results and exceptions to check outcomes.

The distinction that matters most: is the failure about the *platform* (failure outcomes) or
about the *probe's path to it* (inconclusive outcomes, excluded from availability)?
"""

from __future__ import annotations

import json
import socket
from collections.abc import Mapping
from dataclasses import dataclass

import httpx

from observatory.catalog.schema import CheckSpec
from observatory.domain.enums import CheckOutcome
from observatory.http.errors import describe, find_in_chain, is_tls_failure, is_untrusted_chain

BLOCKING_STATUSES = frozenset({401, 403, 451})


@dataclass(frozen=True, slots=True)
class Classification:
    outcome: CheckOutcome
    error_type: str | None = None
    message: str | None = None


SUCCESS = Classification(CheckOutcome.SUCCESS)


def classify_exception(exc: BaseException) -> Classification:
    message = describe(exc)
    if isinstance(exc, httpx.ConnectTimeout):
        return Classification(CheckOutcome.TIMEOUT, "connect_timeout", message)
    if isinstance(exc, httpx.ReadTimeout):
        return Classification(CheckOutcome.TIMEOUT, "read_timeout", message)
    if isinstance(exc, httpx.TimeoutException):
        return Classification(CheckOutcome.TIMEOUT, "timeout", message)
    if isinstance(exc, TimeoutError):
        return Classification(CheckOutcome.TIMEOUT, "total_timeout", "time budget exceeded")
    if find_in_chain(exc, socket.gaierror) is not None:
        return Classification(CheckOutcome.DNS_ERROR, "dns_resolution_failed", message)
    if is_tls_failure(exc):
        return _classify_tls(message)
    if isinstance(exc, httpx.ProxyError):
        return Classification(CheckOutcome.PROBE_ERROR, "proxy_error", message)
    if isinstance(exc, httpx.ConnectError):
        return Classification(CheckOutcome.CONNECTION_ERROR, "connection_failed", message)
    if isinstance(exc, httpx.ReadError | httpx.WriteError | httpx.CloseError):
        return Classification(CheckOutcome.CONNECTION_ERROR, "connection_interrupted", message)
    if isinstance(exc, httpx.TooManyRedirects):
        return Classification(CheckOutcome.PROTOCOL_ERROR, "too_many_redirects", message)
    if isinstance(exc, httpx.RemoteProtocolError | httpx.LocalProtocolError | httpx.DecodingError):
        return Classification(CheckOutcome.PROTOCOL_ERROR, "protocol_error", message)
    if isinstance(exc, httpx.UnsupportedProtocol):
        return Classification(CheckOutcome.PROBE_ERROR, "unsupported_protocol", message)
    if isinstance(exc, OSError):
        return Classification(CheckOutcome.CONNECTION_ERROR, "network_error", message)
    return Classification(CheckOutcome.PROBE_ERROR, "unexpected_error", message)


def _classify_tls(message: str) -> Classification:
    if is_untrusted_chain(message):
        return Classification(
            CheckOutcome.UNTRUSTED_CERTIFICATE,
            "tls_untrusted_chain",
            f"{message} (a certificate not issued by a trusted public CA was presented: "
            "typical of TLS inspection on the probe network)",
        )
    lowered = message.lower()
    if "certificate has expired" in lowered:
        return Classification(CheckOutcome.TLS_ERROR, "tls_certificate_expired", message)
    if "mismatch" in lowered or "doesn't match" in lowered:
        return Classification(CheckOutcome.TLS_ERROR, "tls_hostname_mismatch", message)
    if "certificate_verify_failed" in lowered:
        return Classification(CheckOutcome.TLS_ERROR, "tls_verification_failed", message)
    return Classification(CheckOutcome.TLS_ERROR, "tls_handshake_failed", message)


def classify_response(
    status_code: int,
    headers: Mapping[str, str],
    body: bytes,
    *,
    truncated: bool,
    spec: CheckSpec,
) -> Classification:
    # Cloudflare marks bot challenges explicitly: the platform answered, the probe was filtered.
    if headers.get("cf-mitigated", "").lower() == "challenge":
        return Classification(
            CheckOutcome.BLOCKED, "bot_challenge", f"HTTP {status_code} bot challenge"
        )
    if status_code in spec.expected_statuses:
        return _check_assertions(body, truncated=truncated, spec=spec)
    if status_code == 429:
        return Classification(CheckOutcome.RATE_LIMITED, "http_429", "rate limited by the target")
    if status_code in BLOCKING_STATUSES:
        return Classification(
            CheckOutcome.BLOCKED,
            f"http_{status_code}",
            f"HTTP {status_code}: request refused (bot protection, geo-blocking or access policy)",
        )
    if status_code == 407:
        return Classification(
            CheckOutcome.PROBE_ERROR, "proxy_auth_required", "HTTP 407 from a local proxy"
        )
    return Classification(
        CheckOutcome.HTTP_ERROR, f"http_{status_code}", f"unexpected HTTP {status_code}"
    )


def _check_assertions(body: bytes, *, truncated: bool, spec: CheckSpec) -> Classification:
    assertions = spec.assertions
    if assertions.body_contains and assertions.body_contains.encode() not in body:
        return Classification(
            CheckOutcome.CONTENT_MISMATCH,
            "body_assertion_failed",
            f"expected text not found: {assertions.body_contains!r}",
        )
    if assertions.json_keys:
        if truncated:
            return Classification(
                CheckOutcome.CONTENT_MISMATCH,
                "body_too_large",
                "JSON body exceeds the read limit",
            )
        try:
            payload = json.loads(body)
        except ValueError:
            return Classification(
                CheckOutcome.CONTENT_MISMATCH, "invalid_json", "response is not valid JSON"
            )
        missing = (
            [key for key in assertions.json_keys if key not in payload]
            if isinstance(payload, dict)
            else list(assertions.json_keys)
        )
        if missing:
            return Classification(
                CheckOutcome.CONTENT_MISMATCH,
                "json_assertion_failed",
                f"missing JSON keys: {', '.join(missing)}",
            )
    return SUCCESS
