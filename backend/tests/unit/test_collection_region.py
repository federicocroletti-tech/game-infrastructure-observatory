from __future__ import annotations

import pytest

from observatory.config import Settings
from observatory.services.collection import CollectionError, verify_runtime_region


def settings(region: str = "europe") -> Settings:
    return Settings.model_validate({"database_url": "postgresql://unused", "probe_region": region})


def test_outside_vercel_the_configured_region_applies() -> None:
    assert verify_runtime_region(settings(), {}) is None


def test_matching_vercel_region_is_returned() -> None:
    environ = {"VERCEL": "1", "VERCEL_REGION": "fra1"}
    assert verify_runtime_region(settings("europe"), environ) == "fra1"
    environ = {"VERCEL": "1", "VERCEL_REGION": "gru1"}
    assert verify_runtime_region(settings("south-america"), environ) == "gru1"


@pytest.mark.parametrize(
    ("environ", "code"),
    [
        ({"VERCEL": "1"}, "region_unverifiable"),
        ({"VERCEL": "1", "VERCEL_REGION": "iad1"}, "region_mismatch"),
        ({"VERCEL": "1", "VERCEL_REGION": "syd1"}, "region_unmapped"),
        ({"VERCEL": "1", "VERCEL_REGION": "dev1"}, "region_unmapped"),
    ],
)
def test_unverifiable_or_different_regions_are_refused(environ: dict[str, str], code: str) -> None:
    with pytest.raises(CollectionError) as error:
        verify_runtime_region(settings("europe"), environ)
    assert (error.value.code, error.value.status_code) == (code, 409)
