"""Vercel entrypoint: the FastAPI app, also serving the Angular build (see docs/deployment.md)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from observatory.api.app import create_app  # noqa: E402
from observatory.config import get_settings  # noqa: E402

_settings = get_settings()
_frontend = ROOT / "frontend_dist" / "browser"
if _settings.frontend_dist_dir is None and _frontend.is_dir():
    _settings = _settings.model_copy(update={"frontend_dist_dir": _frontend})

app = create_app(_settings)
