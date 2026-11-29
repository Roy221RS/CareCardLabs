"""Keep the test suite deterministic regardless of the developer's .env or DB.

The backend loads the repo-root .env at import time. Tests must always use
offline providers unless a test explicitly injects a stand-in, so a local
``LLM_PROVIDER=gemini`` or a Sarvam key never spends credits or makes network
calls during pytest.

Tests also get their own SQLite file: a developer's demo database may contain
synthetic patients and consultations from earlier runs, but the contract tests
must start from the neutral seed patient every time.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="carecard-tests-")
os.environ["CARECARD_DB_PATH"] = str(Path(_TEST_DB_DIR.name) / "app.db")
os.environ["LLM_PROVIDER"] = "mock"
os.environ["STT_PROVIDER"] = "mock"
os.environ["TTS_PROVIDER"] = "mock"


def pytest_unconfigure(config) -> None:  # noqa: ANN001, ARG001
    _TEST_DB_DIR.cleanup()
