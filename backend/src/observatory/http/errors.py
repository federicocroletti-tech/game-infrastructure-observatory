"""Inspection helpers for exceptions raised by httpx / httpcore / ssl."""

from __future__ import annotations

import ssl

_UNTRUSTED_CHAIN_MARKERS = (
    "self-signed certificate in certificate chain",
    "self signed certificate in certificate chain",
    "unable to get local issuer certificate",
)


def exception_chain(exc: BaseException) -> list[BaseException]:
    chain: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None and current not in chain:
        chain.append(current)
        current = current.__cause__ or current.__context__
    return chain


def find_in_chain[E: BaseException](exc: BaseException, kind: type[E]) -> E | None:
    for item in exception_chain(exc):
        if isinstance(item, kind):
            return item
    return None


def is_tls_failure(exc: BaseException) -> bool:
    if find_in_chain(exc, ssl.SSLError) is not None:
        return True
    text = str(exc).lower()
    return (
        "certificate_verify_failed" in text
        or "certificate verify failed" in text
        or "[ssl" in text
        or is_untrusted_chain(text)
    )


def is_untrusted_chain(message: str) -> bool:
    lowered = message.lower()
    return any(marker in lowered for marker in _UNTRUSTED_CHAIN_MARKERS)


def describe(exc: BaseException, limit: int = 500) -> str:
    text = str(exc).strip() or type(exc).__name__
    return f"{type(exc).__name__}: {text}"[:limit]
