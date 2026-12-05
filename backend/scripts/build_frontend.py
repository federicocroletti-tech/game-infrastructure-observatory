"""Vercel build step: compile the Angular frontend into ``backend/frontend_dist``.

Needs the repository's ``frontend/`` directory in the build, i.e. the Vercel project setting
"Include files outside the root directory in the Build Step" (enabled by default).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = BACKEND.parent / "frontend"
OUTPUT = BACKEND / "frontend_dist"


def main() -> None:
    if not (FRONTEND / "package-lock.json").is_file():
        sys.exit(f"frontend sources not found at {FRONTEND}")
    npm = shutil.which("npm")
    if npm is None:
        sys.exit("npm is not available in the build environment")
    shutil.rmtree(OUTPUT, ignore_errors=True)
    subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=FRONTEND, check=True)
    subprocess.run([npm, "run", "build", "--", f"--output-path={OUTPUT}"], cwd=FRONTEND, check=True)
    if not (OUTPUT / "browser" / "index.html").is_file():
        sys.exit("the Angular build did not produce browser/index.html")


if __name__ == "__main__":
    main()
