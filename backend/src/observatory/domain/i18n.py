"""Localized text helpers. Human-readable texts produced by the backend carry both languages."""

from __future__ import annotations

from typing import Literal, TypedDict

Locale = Literal["en", "it"]
SUPPORTED_LOCALES: tuple[Locale, ...] = ("en", "it")


class LocalizedText(TypedDict):
    en: str
    it: str


def lt(en: str, it: str) -> LocalizedText:
    return {"en": en, "it": it}


def untranslated(text: str) -> LocalizedText:
    """Wrap text published by a third party (e.g. an official incident title) as-is."""
    return {"en": text, "it": text}
