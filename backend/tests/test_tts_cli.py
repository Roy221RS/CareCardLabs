"""Member C — TTS smoke-test CLI (no network, no frontend, no new deps)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.providers import tts_cli


def _settings(key: str | None = "test-key") -> SimpleNamespace:
    return SimpleNamespace(
        tts_provider="sarvam",
        sarvam_api_key=key,
        sarvam_tts_model="bulbul:v3",
        sarvam_tts_speaker="",
        sarvam_tts_pace=0.9,
    )


def _summary(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    return json.loads(capsys.readouterr().out)


def test_dotenv_loader_reads_repo_env_without_overwriting(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_cli = tmp_path / "repo" / "backend" / "app" / "providers" / "tts_cli.py"
    fake_cli.parent.mkdir(parents=True)
    fake_cli.write_text("", encoding="utf-8")
    (tmp_path / "repo" / ".env").write_text(
        "SARVAM_API_KEY= test-key # inline comment\nLLM_PROVIDER=mock\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(tts_cli, "__file__", str(fake_cli))
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")

    tts_cli._load_dotenv()

    assert os.environ["SARVAM_API_KEY"] == "test-key"
    assert os.environ["LLM_PROVIDER"] == "openai_compat"


def test_dry_run_never_calls_a_provider(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(tts_cli, "settings", _settings())

    def forbidden() -> None:
        raise AssertionError("get_tts must not be called in dry-run mode")

    monkeypatch.setattr(tts_cli, "get_tts", forbidden)
    assert tts_cli.main(["--dry-run", "--language", "hi", "--text", "one. two."]) == 0
    summary = _summary(capsys)
    assert summary["mode"] == "dry-run"
    assert summary["language_code"] == "hi-IN"
    assert summary["chunks"] == 2
    assert summary["key_configured"] is True
    assert summary["provider"] == "sarvam"
    assert "audio" not in summary


def test_dry_run_uses_demo_script_language(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(tts_cli, "settings", _settings())
    assert tts_cli.main(["--dry-run", "--demo", "kanglish_child_fever"]) == 0
    assert _summary(capsys)["language_code"] == "kn-IN"


def test_dry_run_counts_long_text_chunks(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(tts_cli, "settings", _settings())
    text = ("This is a sentence. " * 200).strip()
    assert tts_cli.main(["--dry-run", "--language", "en", "--text", text]) == 0
    summary = _summary(capsys)
    assert summary["chunks"] > 1
    assert summary["text_chars"] == len(text)


def test_mock_writes_marker_bytes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setattr(tts_cli, "settings", _settings(key=None))
    out = tmp_path / "nested" / "tts.mp3"
    assert (
        tts_cli.main(
            ["--mock", "--language", "en", "--text", "hello", "--out", str(out)]
        )
        == 0
    )
    assert out.read_bytes() == b"ID3-MOCK-AUDIO"
    summary = _summary(capsys)
    assert summary["provider"] == "mock"
    assert summary["bytes_written"] == len(b"ID3-MOCK-AUDIO")


class _FakeTTS:
    def __init__(self, supported: bool = True, audio: bytes = b"MP3-BYTES") -> None:
        self.supported = supported
        self.audio = audio

    def supports(self, language: str) -> bool:
        return self.supported

    async def synthesize(self, text: str, language: str) -> bytes:
        if self.audio == b"FAIL":
            raise RuntimeError("boom")
        return self.audio


def test_live_mode_writes_provider_audio(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setattr(tts_cli, "settings", _settings())
    monkeypatch.setattr(tts_cli, "get_tts", lambda: _FakeTTS())
    out = tmp_path / "live.mp3"
    assert tts_cli.main(["--language", "kn", "--out", str(out)]) == 0
    assert out.read_bytes() == b"MP3-BYTES"
    summary = _summary(capsys)
    assert summary["provider"] == "_FakeTTS"
    assert summary["language_code"] == "kn-IN"
    assert summary["bytes_written"] == len(b"MP3-BYTES")


def test_unsupported_language_exits_2_without_writing(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(tts_cli, "settings", _settings())
    monkeypatch.setattr(tts_cli, "get_tts", lambda: _FakeTTS(supported=False))
    out = tmp_path / "unsupported.mp3"
    assert tts_cli.main(["--language", "hi", "--out", str(out)]) == 2
    assert "TTS not available for hi" in capsys.readouterr().err
    assert not out.exists()


def test_provider_failure_exits_3(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(tts_cli, "settings", _settings())
    monkeypatch.setattr(tts_cli, "get_tts", lambda: _FakeTTS(audio=b"FAIL"))
    out = tmp_path / "failed.mp3"
    assert tts_cli.main(["--out", str(out)]) == 3
    assert "synthesis failed: boom" in capsys.readouterr().err
    assert not out.exists()


def test_empty_text_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tts_cli, "settings", _settings())
    assert tts_cli.main(["--mock", "--text", "   "]) == 2
