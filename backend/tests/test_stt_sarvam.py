"""Member C — Sarvam Saaras v4 REST + batch diarization (mocked HTTP)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.providers import stt_sarvam


def _settings(key: str = "test-key") -> SimpleNamespace:
    return SimpleNamespace(sarvam_api_key=key)


class FakeResponse:
    def __init__(self, status: int, payload: dict[str, Any] | None = None, text: str = ""):
        self.status_code = status
        self._payload = payload if payload is not None else {}
        self.text = text

    def json(self) -> dict[str, Any]:
        return self._payload


class FakeClient:
    def __init__(self, responses: list[FakeResponse], calls: list[dict[str, Any]]) -> None:
        self._responses = responses
        self._calls = calls

    async def __aenter__(self) -> "FakeClient":
        return self

    async def __aexit__(self, *_args: Any) -> None:
        return None

    async def request(self, method: str, url: str, **kwargs: Any) -> FakeResponse:
        self._calls.append({"method": method, "url": url, **kwargs})
        return self._responses.pop(0)


def _install_client(
    monkeypatch: pytest.MonkeyPatch, responses: list[FakeResponse], calls: list[dict[str, Any]]
) -> None:
    monkeypatch.setattr(
        stt_sarvam.httpx,
        "AsyncClient",
        lambda *args, **kwargs: FakeClient(responses, calls),
    )


def _diarized_payload() -> dict[str, Any]:
    return {
        "transcript": "Hello doctor, kal raat 101 tha. Dolo 650 after food.",
        "language_code": "hi-IN",
        "language_probability": 0.97,
        "diarized_transcript": {
            "entries": [
                {
                    "transcript": "Hello doctor, kal raat 101 tha",
                    "start_time_seconds": 0.5,
                    "end_time_seconds": 4.0,
                    "speaker_id": "SPEAKER_00",
                },
                {
                    "transcript": "Dolo 650 after food",
                    "start_time_seconds": 4.2,
                    "end_time_seconds": 7.0,
                    "speaker_id": "SPEAKER_01",
                },
            ]
        },
    }


def test_infer_rest_speaker_uses_only_clear_cues() -> None:
    assert stt_sarvam.infer_rest_speaker("Hello doctor, kal raat 101 tha") == "patient"
    assert stt_sarvam.infer_rest_speaker("Hello, Doc.") == "patient"
    assert stt_sarvam.infer_rest_speaker("Please help me doctor") == "patient"
    assert stt_sarvam.infer_rest_speaker("The doctor said to rest") == "patient"
    assert stt_sarvam.infer_rest_speaker("Dolo 650 after food, twice daily") == "doctor"
    assert stt_sarvam.infer_rest_speaker("I'll prescribe these medicines to you") == "doctor"
    assert stt_sarvam.infer_rest_speaker("Take rest and sleep well") == "doctor"
    assert stt_sarvam.infer_rest_speaker("The weather is fine") == "unknown"


def test_normalize_language_avoids_invented_codes() -> None:
    assert stt_sarvam.normalize_language("hi") == "hi-IN"
    assert stt_sarvam.normalize_language("Kannada") == "kn-IN"
    assert stt_sarvam.normalize_language("en-IN") == "en-IN"
    assert stt_sarvam.normalize_language("mixed") is None
    assert stt_sarvam.normalize_language("ta") is None


def test_load_keyterms_uses_brands_and_aliases(tmp_path: Path) -> None:
    source = tmp_path / "drugs.json"
    source.write_text(
        json.dumps([{"brand": "Dolo 650", "aliases": ["dolo", "dollo"]}]), encoding="utf-8"
    )
    assert stt_sarvam.load_keyterms(source) == ["Dolo 650", "dolo", "dollo"]


def test_rest_response_preserves_text_timestamps_and_mixed_language() -> None:
    segments = stt_sarvam.parse_rest_response(
        {
            "transcript": "kal raat 101 tha, ok doctor",
            "language_code": "hi-IN",
            "language_probability": 0.88,
            "segments": [{"text": "kal raat 101 tha", "start": 1.25, "end": 3.5}],
        },
        offset_ms=5000,
    )
    assert len(segments) == 1
    assert segments[0].speaker == "patient"  # live cue; batch diarization may refine it
    assert segments[0].text == "kal raat 101 tha"
    assert segments[0].language == "mixed"  # romanized Hindi + English words
    assert segments[0].confidence == pytest.approx(0.88)
    assert (segments[0].start_ms, segments[0].end_ms) == (6250, 8500)


def test_transcribe_chunk_posts_codemix_form_and_keyterms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(stt_sarvam, "settings", _settings())
    monkeypatch.setattr(stt_sarvam, "load_keyterms", lambda: ["Dolo 650"])
    _install_client(
        monkeypatch,
        [FakeResponse(200, {"transcript": "Dolo 650", "language_code": "hi-IN"})],
        calls,
    )
    result = asyncio.run(
        stt_sarvam.SarvamSTT().transcribe_chunk(b"audio-bytes", "audio/webm", "mixed")
    )
    assert result[0].text == "Dolo 650"
    assert calls[0]["method"] == "POST"
    assert calls[0]["url"] == "https://api.sarvam.ai/speech-to-text"
    assert calls[0]["headers"]["api-subscription-key"] == "test-key"
    assert calls[0]["data"]["model"] == "saaras:v4"
    assert calls[0]["data"]["mode"] == "codemix"
    assert json.loads(calls[0]["data"]["keyterms"]) == ["Dolo 650"]
    assert "language_code" not in calls[0]["data"]
    assert calls[0]["files"]["file"][0] == "chunk.webm"


def test_transcribe_chunk_strips_codec_parameters_from_mime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(stt_sarvam, "settings", _settings())
    monkeypatch.setattr(stt_sarvam, "load_keyterms", lambda: [])
    _install_client(
        monkeypatch,
        [FakeResponse(200, {"transcript": "ok", "language_code": "en-IN"})],
        calls,
    )
    asyncio.run(
        stt_sarvam.SarvamSTT().transcribe_chunk(
            b"audio-bytes", "audio/webm;codecs=opus", "en"
        )
    )
    assert calls[0]["files"]["file"][0] == "chunk.webm"
    assert calls[0]["files"]["file"][2] == "audio/webm"


def test_rest_retries_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    sleeps: list[float] = []
    monkeypatch.setattr(stt_sarvam, "settings", _settings())
    monkeypatch.setattr(stt_sarvam, "load_keyterms", lambda: [])

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(stt_sarvam.asyncio, "sleep", fake_sleep)
    _install_client(
        monkeypatch,
        [
            FakeResponse(429, text="quota"),
            FakeResponse(200, {"transcript": "ok", "language_code": "en-IN"}),
        ],
        calls,
    )
    assert asyncio.run(
        stt_sarvam.SarvamSTT().transcribe_chunk(b"a", "audio/wav", "en")
    )[0].text == "ok"
    assert len(calls) == 2
    assert sleeps == [1.0]


def test_diarization_auto_detects_patient_greeting() -> None:
    segments = stt_sarvam.parse_diarized_response(_diarized_payload(), "auto")
    assert [item.speaker for item in segments] == ["patient", "doctor"]
    assert [item.start_ms for item in segments] == [500, 4200]
    assert segments[0].language == "mixed"


def test_diarization_any_doctor_mention_marks_that_speaker_patient() -> None:
    payload = {
        "language_code": "en-IN",
        "diarized_transcript": {
            "entries": [
                {
                    "transcript": "Dolo 650 after food",
                    "speaker_id": "0",
                    "start_time_seconds": 0.5,
                    "end_time_seconds": 4.0,
                },
                {
                    "transcript": "Thank you doctor",
                    "speaker_id": "1",
                    "start_time_seconds": 4.2,
                    "end_time_seconds": 6.0,
                },
            ]
        },
    }
    segments = stt_sarvam.parse_diarized_response(payload, "auto")
    assert [item.speaker for item in segments] == ["doctor", "patient"]


def test_diarization_per_turn_cues_override_shared_speaker_id() -> None:
    payload = {
        "language_code": "en-IN",
        "diarized_transcript": {
            "entries": [
                {
                    "transcript": "Thank you doctor",
                    "speaker_id": "0",
                    "start_time_seconds": 0.5,
                    "end_time_seconds": 2.0,
                },
                {
                    "transcript": "I'll prescribe these medicines to you",
                    "speaker_id": "0",
                    "start_time_seconds": 2.2,
                    "end_time_seconds": 5.0,
                },
                {
                    "transcript": "You can have Pan-D",
                    "speaker_id": "0",
                    "start_time_seconds": 5.2,
                    "end_time_seconds": 7.0,
                },
                {
                    "transcript": "Take rest and drink a lot of water",
                    "speaker_id": "0",
                    "start_time_seconds": 7.2,
                    "end_time_seconds": 9.0,
                },
            ]
        },
    }
    segments = stt_sarvam.parse_diarized_response(payload, "auto")
    assert [item.speaker for item in segments] == ["patient", "doctor", "doctor", "doctor"]


def test_single_patient_voice_greeting_is_not_mislabeled_doctor() -> None:
    payload = {
        "language_code": "kn-IN",
        "diarized_transcript": {
            "entries": [
                {
                    "transcript": "Hello Doctor, ನನಗೆ ಸ್ವಲ್ಪ cold ಆಗಿದೆ",
                    "speaker_id": "0",
                    "start_time_seconds": 0.5,
                    "end_time_seconds": 4.0,
                },
                {
                    "transcript": "I don't know what the issue is",
                    "speaker_id": "0",
                    "start_time_seconds": 4.2,
                    "end_time_seconds": 8.0,
                },
            ]
        },
    }
    assert stt_sarvam.infer_doctor_speaker(payload["diarized_transcript"]["entries"]) == ""
    segments = stt_sarvam.parse_diarized_response(payload, "auto")
    assert [item.speaker for item in segments] == ["patient", "patient"]


def test_diarization_explicit_doctor_speaker() -> None:
    segments = stt_sarvam.parse_diarized_response(_diarized_payload(), 0)
    assert [item.speaker for item in segments] == ["doctor", "patient"]


def test_batch_job_workflow_returns_labeled_segments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(stt_sarvam, "settings", _settings())
    monkeypatch.setattr(stt_sarvam, "load_keyterms", lambda: ["Dolo 650"])

    async def no_sleep(seconds: float) -> None:
        return None

    monkeypatch.setattr(stt_sarvam.asyncio, "sleep", no_sleep)
    _install_client(
        monkeypatch,
        [
            FakeResponse(202, {"job_id": "job-1"}),
            FakeResponse(200, {"upload_urls": {"clip.wav": {"file_url": "https://upload"}}}),
            FakeResponse(200, {}),
            FakeResponse(200, {"job_state": "Running"}),
            FakeResponse(
                200,
                {
                    "job_state": "Completed",
                    "job_details": [
                        {"state": "Success", "outputs": [{"file_name": "0.json"}]}
                    ],
                },
            ),
            FakeResponse(200, {"download_urls": {"0.json": {"file_url": "https://result"}}}),
            FakeResponse(200, _diarized_payload()),
        ],
        calls,
    )
    batch = stt_sarvam.SarvamBatchSTT()
    result = asyncio.run(
        batch.transcribe_file(b"audio", "clip.wav", "audio/wav", "mixed", "auto")
    )
    assert [item.speaker for item in result] == ["patient", "doctor"]
    assert batch.last_job_id == "job-1"
    assert batch.last_doctor_speaker == "1"
    assert [call["method"] for call in calls] == ["POST", "POST", "PUT", "POST", "GET", "POST", "GET"]
    assert calls[0]["json"]["job_parameters"]["with_diarization"] is True
    assert calls[0]["json"]["job_parameters"]["num_speakers"] == 2
    assert calls[2]["url"] == "https://upload"
    assert calls[2]["content"] == b"audio"
    assert "api-subscription-key" not in calls[2]["headers"]
    assert calls[6]["url"] == "https://result"
