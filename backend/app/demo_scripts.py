"""Loader for Member C's demo scripts (data/demo_scripts/*.json)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "data" / "demo_scripts"
_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def list_scripts() -> list[dict[str, Any]]:
    if not SCRIPTS_DIR.is_dir():
        return []
    scripts: list[dict[str, Any]] = []
    for path in sorted(SCRIPTS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        scripts.append(
            {
                "id": data.get("id", path.stem),
                "patient_name": data.get("patient_name"),
                "language": data.get("language"),
                "segment_count": len(data.get("segments", [])),
            }
        )
    return scripts


def load_script(script_id: str) -> dict[str, Any] | None:
    if not _SAFE_ID.match(script_id):
        return None
    path = SCRIPTS_DIR / f"{script_id}.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
