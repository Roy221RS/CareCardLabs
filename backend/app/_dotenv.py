"""Tiny stdlib .env loader for local runs (Member C).

The repo-root ``.env`` is gitignored. Loading it at package import means
``app.config.Settings`` sees the same values whether the app starts through
uvicorn or through a ``python -m app...`` CLI. Real environment variables always
win, so tests and deployment configs can override the file.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def load_repo_dotenv() -> None:
    """Populate os.environ from .env without overwriting existing values."""
    if not ENV_PATH.is_file():
        return
    for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.split("#", 1)[0].strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
