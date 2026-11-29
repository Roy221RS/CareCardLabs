"""B-side Phase 2 API flow, using test-local stand-ins for Member C's pieces."""

from __future__ import annotations

import json
import re
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app

TEST_SCRIPT = {
    "id": "test_fever",
    "patient_name": "Ramesh Kumar",
    "language": "hi",
    "segments": [
        {
            "speaker": "patient",
            "text": "umm mujhe teen din se fever hai",
            "language": "mixed",
            "confidence": 0.93,
            "delay_ms": 0,
        },
        {
            "speaker": "doctor",
            "text": "Dolo 650, one tablet twice... no, thrice daily",
            "language": "en",
            "confidence": 0.91,
            "delay_ms": 0,
        },
        {
            "speaker": "doctor",
            "text": "Kal raat 101 tha",
            "language": "mixed",
            "confidence": 0.62,
            "delay_ms": 0,
        },
    ],
}


@pytest.fixture
def demo_env(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    scripts_dir = tmp_path / "demo_scripts"
    scripts_dir.mkdir()
    (scripts_dir / "test_fever.json").write_text(
        json.dumps(TEST_SCRIPT), encoding="utf-8"
    )
    monkeypatch.setattr("app.demo_scripts.SCRIPTS_DIR", scripts_dir)
    monkeypatch.setitem(
        sys.modules,
        "app.pipeline.cleanup",
        SimpleNamespace(
            clean_text=lambda raw, language: re.sub(r"\bum+\b", "", raw).strip()
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "app.pipeline.corrections",
        SimpleNamespace(
            detect_corrections=lambda text: [
                {
                    "field_guess": "frequency",
                    "previous": "twice daily",
                    "final": "thrice daily",
                    "span": "twice... no, thrice daily",
                }
            ]
            if "no, thrice" in text
            else []
        ),
    )


def test_demo_consultation_flow(demo_env: None) -> None:
    with TestClient(app) as client:
        scripts = client.get("/api/demo/scripts")
        assert scripts.status_code == 200
        assert any(s["id"] == "test_fever" for s in scripts.json())

        created = client.post(
            "/api/consultations",
            json={"patient_id": 1, "demo_script_id": "test_fever"},
        )
        assert created.status_code == 201
        consultation_id = created.json()["id"]
        assert created.json()["status"] == "consent_pending"

        with client.websocket_connect(
            f"/ws/consultations/{consultation_id}/transcript"
        ) as ws:
            assert ws.receive_json()["type"] == "error"

        assert client.post(f"/api/consultations/{consultation_id}/consent").json()[
            "status"
        ] == "recording"

        with client.websocket_connect(
            f"/ws/consultations/{consultation_id}/transcript"
        ) as ws:
            assert ws.receive_json() == {"type": "status", "status": "recording"}
            messages = [ws.receive_json() for _ in range(3)]
            assert ws.receive_json() == {"type": "status", "status": "ended"}

        first = messages[0]
        assert first["type"] == "segment"
        assert "umm" not in first["segment"]["clean_text"]
        assert "umm" in first["segment"]["raw_text"]

        second = messages[1]
        assert any(t["kind"] == "medicine" for t in second["tags"])
        assert any(t["kind"] == "correction" for t in second["tags"])
        assert second["segment"]["corrections"][0]["final"] == "thrice daily"

        assert messages[2]["segment"]["flagged"] is True
        assert any(t["kind"] == "unclear_audio" for t in messages[2]["tags"])

        patched = client.patch(
            f"/api/segments/{first['segment']['id']}",
            json={"speaker": "doctor"},
        )
        assert patched.status_code == 200
        assert patched.json()["speaker"] == "doctor"
        assert patched.json()["doctor_fixed"] is True

        ended = client.post(f"/api/consultations/{consultation_id}/end")
        assert ended.status_code == 200
        assert ended.json()["status"] == "ended"
