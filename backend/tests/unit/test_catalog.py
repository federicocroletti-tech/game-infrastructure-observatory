from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from observatory.adapters.registry import build_adapters
from observatory.catalog.schema import Catalog, load_catalog
from observatory.config import DEFAULT_CATALOG_PATH
from observatory.domain.enums import ComponentCategory

CHECK = {
    "id": "steam.web",
    "platform": "steam",
    "category": "web",
    "name": {"en": "Steam", "it": "Steam"},
    "url": "https://store.steampowered.com/",
    "verifies": {"en": "x", "it": "x"},
}


def test_default_catalog_is_valid_and_covers_every_platform() -> None:
    platforms = set(build_adapters())
    catalog = load_catalog(DEFAULT_CATALOG_PATH, known_platforms=platforms)
    assert {check.platform for check in catalog.checks} == platforms
    for spec in catalog.enabled_specs():
        assert spec.url.startswith("https://")
        assert spec.interval_seconds >= 60
        assert spec.timeout_seconds <= 30


def test_login_is_checked_separately_from_web_for_every_platform() -> None:
    catalog = load_catalog(DEFAULT_CATALOG_PATH)
    by_platform: dict[str, set[ComponentCategory]] = {}
    for check in catalog.checks:
        by_platform.setdefault(check.platform, set()).add(check.category)
    for categories in by_platform.values():
        assert {ComponentCategory.WEB, ComponentCategory.LOGIN} <= categories


def test_defaults_are_applied_and_overrides_respected() -> None:
    catalog = Catalog.model_validate(
        {
            "defaults": {"interval_seconds": 120},
            "checks": [CHECK, {**CHECK, "id": "steam.api", "interval_seconds": 300}],
        }
    )
    first, second = catalog.enabled_specs()
    assert (first.interval_seconds, first.expected_statuses, first.method) == (120, (200,), "GET")
    assert second.interval_seconds == 300


@pytest.mark.parametrize(
    "override",
    [
        {"url": "http://store.steampowered.com/"},
        {"id": "xbox.web"},
        {"interval_seconds": 5},
        {"unexpected": True},
    ],
)
def test_invalid_checks_are_rejected(override: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Catalog.model_validate({"checks": [{**CHECK, **override}]})


def test_duplicate_ids_are_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate"):
        Catalog.model_validate({"checks": [CHECK, CHECK]})


def test_unknown_platform_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "catalog.toml"
    path.write_text(
        '[[checks]]\nid = "nintendo.web"\nplatform = "nintendo"\ncategory = "web"\n'
        'name = { en = "N", it = "N" }\nurl = "https://example.com/"\n'
        'verifies = { en = "x", it = "x" }\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown platforms"):
        load_catalog(path, known_platforms={"steam"})
