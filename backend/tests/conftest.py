"""Keep the test suite deterministic regardless of the developer's .env or DB.

The backend loads the repo-root .env at import time. Tests must always use
offline providers unless a test explicitly injects a stand-in, so a local
``LLM_PROVIDER=gemini`` or a Sarvam key never spends credits or makes network
calls during pytest.

Tests also get their own SQLite file and audio cache: a developer's demo
database may contain synthetic patients, consultations and cached MP3s from
earlier runs, but the contract tests must start from a neutral state every time.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="carecard-tests-")
os.environ["CARECARD_DB_PATH"] = str(Path(_TEST_DB_DIR.name) / "app.db")
os.environ["CARECARD_AUDIO_DIR"] = str(Path(_TEST_DB_DIR.name) / "audio")
os.environ["LLM_PROVIDER"] = "mock"
os.environ["STT_PROVIDER"] = "mock"
os.environ["TTS_PROVIDER"] = "mock"


@pytest.fixture
def patient_id() -> int:
    """A doctor-entered patient for tests that only need a patient row."""
    from app.db import SessionLocal
    from app.models import Patient

    with SessionLocal() as session:
        patient = Patient(name="Test Patient", preferred_language="en", is_demo=False)
        session.add(patient)
        session.commit()
        session.refresh(patient)
        return int(patient.id)


def pytest_unconfigure(config) -> None:  # noqa: ANN001, ARG001
    # Release SQLite handles before removing the temporary directory on Windows.
    try:
        from app.db import engine

        engine.dispose()
    except Exception:  # pragma: no cover - best-effort cleanup only
        pass
    _TEST_DB_DIR.cleanup()
