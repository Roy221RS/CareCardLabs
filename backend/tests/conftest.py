"""Keep the test suite deterministic regardless of the developer's .env.

The backend loads the repo-root .env at import time. Tests must always use
offline providers unless a test explicitly injects a stand-in, so a local
``LLM_PROVIDER=gemini`` or a Sarvam key never spends credits or makes network
calls during pytest.
"""

from __future__ import annotations

import os

os.environ["LLM_PROVIDER"] = "mock"
os.environ["STT_PROVIDER"] = "mock"
os.environ["TTS_PROVIDER"] = "mock"
