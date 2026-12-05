from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from observatory.api.app import create_app
from tests.factories import make_settings


def test_spa_is_served_while_api_routes_keep_priority(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<!doctype html><title>GIO</title>", encoding="utf-8")
    (tmp_path / "main.js").write_text("console.log('gio')", encoding="utf-8")
    app = create_app(make_settings(frontend_dist_dir=tmp_path), configure_logs=False)
    with TestClient(app) as client:
        assert "<title>GIO</title>" in client.get("/").text
        deep_link = client.get("/platforms/steam", headers={"Accept": "text/html"})
        assert (deep_link.status_code, "<title>GIO</title>" in deep_link.text) == (200, True)
        assert client.get("/main.js").text == "console.log('gio')"
        assert client.get("/api/v1/health/live").json() == {"status": "ok"}
        missing = client.get("/api/v1/unknown", headers={"Accept": "application/json"})
        assert (missing.status_code, missing.json()["error"]["code"]) == (404, "not_found")


@pytest.mark.parametrize(("enabled", "expected"), [(False, None), (True, "testclient")])
def test_access_log_includes_client_ip_only_when_enabled(
    caplog: pytest.LogCaptureFixture, enabled: bool, expected: str | None
) -> None:
    app = create_app(make_settings(log_client_ip=enabled), configure_logs=False)
    with caplog.at_level(logging.DEBUG, logger="observatory.api.access"), TestClient(app) as client:
        client.get("/api/v1/health/live")
    records = [r for r in caplog.records if r.getMessage() == "http_request"]
    assert records
    assert {getattr(record, "client", "missing") for record in records} == {expected}
