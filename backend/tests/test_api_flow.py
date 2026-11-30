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


TEST_SCRIPT_KN = {
    "id": "test_cough_kn",
    "language": "kn",
    "segments": [
        {
            "speaker": "patient",
            "text": "enna dinadalli kai navu ira beku",
            "language": "mixed",
            "confidence": 0.93,
            "delay_ms": 0,
        },
        {
            "speaker": "doctor",
            "text": "Dolo 650, one tablet thrice daily",
            "language": "en",
            "confidence": 0.91,
            "delay_ms": 0,
        },
        {
            "speaker": "doctor",
            "text": "Two days rest",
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
    (scripts_dir / "test_cough_kn.json").write_text(
        json.dumps(TEST_SCRIPT_KN), encoding="utf-8"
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
            json={"patient_id": _new_patient_id(client), "demo_script_id": "test_fever"},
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


@pytest.fixture
def extractor_env(monkeypatch: pytest.MonkeyPatch, demo_env: None) -> tuple:
    """Test-local stand-in for Member C's extractor."""
    calls: list[list] = []
    state: dict[str, bool] = {"add_unsourced_medicine": False}

    async def fake_generate_soap(segments, patient):
        calls.append(segments)
        ids = [s.id for s in segments]
        medicines = [
            {
                "id": "med1",
                "brand": "Dolo 650",
                "generic": "Paracetamol",
                "strength": "650 mg",
                "dose": "1 tablet",
                "frequency": "thrice daily",
                "timing": "after food",
                "duration": "3 days",
                "corrected": {
                    "field": "frequency",
                    "previous": "twice daily",
                    "final": "thrice daily",
                },
                "source_segment_ids": [ids[1]],
            }
        ]
        if state["add_unsourced_medicine"]:
            medicines.append(
                {"id": "med2", "brand": "Mystery 999", "source_segment_ids": []}
            )
        return {
            "subjective": {
                "chief_complaint": "Fever",
                "symptoms": [
                    {
                        "id": "sym1",
                        "name": "Fever",
                        "duration": "3 days",
                        "source_segment_ids": [ids[0]],
                    }
                ],
                "history_notes": None,
            },
            "objective": {"vitals": [], "findings": []},
            "assessment": {
                "provisional_diagnosis": "Viral fever",
                "icd10_suggested": {
                    "code": "B34.9",
                    "label": "Viral infection, unspecified",
                    "is_suggestion": True,
                },
                "source_segment_ids": [ids[0]],
            },
            "plan": {
                "medicines": medicines,
                "lab_orders": [],
                "follow_up": "After 3 days",
                "follow_up_source_segment_ids": [ids[1]],
                "advice": [
                    {
                        "id": "adv1",
                        "text": "Drink plenty of water",
                        "category": "hydration",
                        "source_segment_ids": [ids[1]],
                    }
                ],
            },
            "missing_fields": ["objective.findings", "plan.lab_orders"],
        }

    async def fake_generate_care_card(note, patient, language):
        return {
            "language": language,
            "greeting": "नमस्ते",
            "medicine_schedule": [
                {
                    "medicine_id": "med1",
                    "name_local": "डोलो 650 (Dolo 650)",
                    "morning": True,
                    "afternoon": True,
                    "night": True,
                    "food": "after",
                    "days": 3,
                    "instruction_local": "after food",
                }
            ],
            "diet": [],
            "rest": "Rest",
            "hydration": "Plenty of water",
            "red_flags": ["Saans lene mein dikkat ho toh turant aana"],
            "follow_up": "After 3 days",
        }

    monkeypatch.setitem(
        sys.modules,
        "app.pipeline.extractor",
        SimpleNamespace(
            generate_soap=fake_generate_soap,
            generate_care_card=fake_generate_care_card,
        ),
    )
    return calls, state


def _new_patient_id(client: TestClient) -> int:
    response = client.post(
        "/api/patients", json={"name": "Flow Patient", "preferred_language": "en"}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _ended_demo_consultation(client: TestClient) -> int:
    created = client.post(
        "/api/consultations",
        json={"patient_id": _new_patient_id(client), "demo_script_id": "test_fever"},
    )
    consultation_id = created.json()["id"]
    client.post(f"/api/consultations/{consultation_id}/consent")
    with client.websocket_connect(
        f"/ws/consultations/{consultation_id}/transcript"
    ) as ws:
        for _ in range(5):
            ws.receive_json()
    client.post(f"/api/consultations/{consultation_id}/end")
    return consultation_id


def test_generate_excludes_unclear_and_flags_unsourced(extractor_env: tuple) -> None:
    calls, state = extractor_env
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)

        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        )
        assert generated.status_code == 200
        result = generated.json()
        assert result["note"]["plan"]["medicines"][0]["brand"] == "Dolo 650"
        assert result["note"]["missing_fields"] == [
            "objective.findings",
            "plan.lab_orders",
        ]
        assert result["care_card"]["language"] == "hi"
        # Phase 4: the unconfirmed self-correction is the only open flag.
        assert [f["type"] for f in result["flags"]] == ["correction"]
        assert result["flags"][0]["severity"] == "warn"
        assert not any(f["severity"] == "block" for f in result["flags"])

        # The 0.62-confidence segment is amber and unfixed: never sent to C.
        assert len(calls[0]) == 2
        assert all(s.confidence >= 0.75 for s in calls[0])

        state["add_unsourced_medicine"] = True
        regenerated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        )
        assert regenerated.status_code == 200
        flags = regenerated.json()["flags"]
        assert any(
            flag["type"] == "unsourced" and flag["related_item_id"] == "med2"
            for flag in flags
        )


def test_edits_resolutions_and_approval(extractor_env: tuple) -> None:
    _, state = extractor_env
    from sqlmodel import select

    from app.db import SessionLocal
    from app.models import AuditLog

    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        state["add_unsourced_medicine"] = True
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()
        note_id = generated["note_id"]
        card_id = generated["care_card_id"]

        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 409

        patched = client.patch(
            f"/api/notes/{note_id}",
            json={"field_path": "plan.medicines", "value": "med2", "remove": True},
        )
        assert patched.status_code == 200
        assert not any(f["type"] == "unsourced" for f in patched.json()["flags"])

        warning = next(f for f in patched.json()["flags"] if f["type"] == "correction")
        resolved = client.post(
            f"/api/flags/{warning['id']}/resolve",
            json={"action": "acknowledged", "note": "confirmed thrice daily"},
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "acknowledged"

        broken_card = client.patch(
            f"/api/care-cards/{card_id}",
            json={"field_path": "medicine_schedule", "value": "med1", "remove": True},
        )
        assert any(
            f["type"] == "care_card_mismatch" for f in broken_card.json()["flags"]
        )
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 409

        restored = client.patch(
            f"/api/care-cards/{card_id}",
            json={"content_json": generated["care_card"]},
        )
        assert not any(
            f["type"] == "care_card_mismatch" for f in restored.json()["flags"]
        )
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200

        review = client.get(f"/api/consultations/{consultation_id}/review")
        assert review.status_code == 200
        assert review.json()["note"]["plan"]["medicines"][0]["brand"] == "Dolo 650"

        with SessionLocal() as session:
            actions = {
                row.action
                for row in session.exec(
                    select(AuditLog).where(
                        AuditLog.consultation_id == consultation_id
                    )
                ).all()
            }
        assert {"note_edit", "care_card_edit", "flag_resolved", "approved"} <= actions


def test_review_contract_and_correction_confirmation(extractor_env: tuple) -> None:
    from sqlmodel import select

    from app.db import SessionLocal
    from app.models import AuditLog

    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()

        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        assert review["consultation"]["status"] == "generated"
        assert review["patient"]["name"] == "Flow Patient"
        assert review["patient"]["allergies"] == []
        assert review["patient"]["active_medicines"] == []
        assert len(review["segments"]) == 3
        assert len([s for s in review["segments"] if s["flagged"]]) == 1
        warning = next(f for f in review["flags"] if f["type"] == "correction")
        assert warning["related_item_id"] == "med1"

        confirmed = client.patch(
            f"/api/notes/{generated['note_id']}",
            json={
                "field_path": "plan.medicines.med1.correction_confirmed",
                "value": True,
            },
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["note"]["plan"]["medicines"][0]["correction_confirmed"] is True
        assert not any(f["type"] == "correction" for f in confirmed.json()["flags"])

        with SessionLocal() as session:
            audit = session.exec(
                select(AuditLog).where(
                    AuditLog.consultation_id == consultation_id,
                    AuditLog.action == "note_edit",
                )
            ).first()
        assert audit is not None
        assert audit.field_path == "plan.medicines.med1.correction_confirmed"
        assert audit.before["plan"]["medicines"][0]["correction_confirmed"] is False
        assert audit.after["plan"]["medicines"][0]["correction_confirmed"] is True

        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200
        approved_review = client.get(f"/api/consultations/{consultation_id}/review").json()
        assert approved_review["consultation"]["status"] == "approved"
        assert approved_review["consultation"]["approved_at"] is not None


def test_reopen_restores_editing_after_approval(extractor_env: tuple) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()
        _acknowledge_open_warnings(client, consultation_id)
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200
        assert (
            client.patch(
                f"/api/notes/{generated['note_id']}",
                json={"soap_json": generated["note"]},
            ).status_code
            == 409
        )

        reopened = client.post(f"/api/consultations/{consultation_id}/reopen")
        assert reopened.status_code == 200, reopened.text
        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        assert review["consultation"]["status"] == "ended"
        assert review["consultation"]["approved_at"] is None
        patched = client.patch(
            f"/api/notes/{generated['note_id']}",
            json={"field_path": "subjective.chief_complaint", "value": "Edited after reopen"},
        )
        assert patched.status_code == 200, patched.text


def _acknowledge_open_warnings(client: TestClient, consultation_id: int) -> None:
    review = client.get(f"/api/consultations/{consultation_id}/review").json()
    for flag in review["flags"]:
        if flag["severity"] == "warn" and flag["status"] == "open":
            assert client.post(
                f"/api/flags/{flag['id']}/resolve",
                json={"action": "acknowledged", "note": "confirmed by doctor"},
            ).status_code == 200


def test_whatsapp_text_requires_approval_and_locks_edits(extractor_env: tuple) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()

        assert (
            client.get(f"/api/care-cards/{generated['care_card_id']}/whatsapp-text").status_code
            == 409
        )
        _acknowledge_open_warnings(client, consultation_id)
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200

        response = client.get(
            f"/api/care-cards/{generated['care_card_id']}/whatsapp-text"
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["phone"] is None
        assert "Dolo 650" in payload["text"]
        assert "☀️" in payload["text"] and "🌤️" in payload["text"] and "🌙" in payload["text"]
        assert "⚠️" in payload["text"]
        assert "Approved by Dr. Demo" in payload["text"]
        assert len(payload["text"]) <= 1500

        assert client.patch(
            f"/api/notes/{generated['note_id']}",
            json={"soap_json": generated["note"]},
        ).status_code == 409
        assert client.patch(
            f"/api/care-cards/{generated['care_card_id']}",
            json={"content_json": generated["care_card"]},
        ).status_code == 409


def test_whatsapp_text_trims_diet_first(extractor_env: tuple) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()
        card = generated["care_card"]
        card["diet"] = ["long diet advice " * 40 for _ in range(10)]

        patched = client.patch(
            f"/api/care-cards/{generated['care_card_id']}",
            json={"content_json": card},
        )
        assert patched.status_code == 200
        _acknowledge_open_warnings(client, consultation_id)
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200

        text = client.get(
            f"/api/care-cards/{generated['care_card_id']}/whatsapp-text"
        ).json()["text"]
        assert len(text) <= 1500
        assert "Dolo 650" in text
        assert "⚠️ Saans lene mein dikkat ho toh turant aana" in text
        assert "long diet advice" not in text


@pytest.fixture
def stt_env(monkeypatch: pytest.MonkeyPatch) -> list:
    """Test-local stand-in for Member C's STT provider."""
    calls: list[tuple] = []

    async def fake_transcribe(audio: bytes, mime: str, hint_lang):
        calls.append((audio, mime, hint_lang))
        return [
            SimpleNamespace(
                speaker="patient",
                text="umm doctor mujhe fever hai",
                language="mixed",
                confidence=0.9,
                start_ms=0,
                end_ms=5000,
            )
        ]

    monkeypatch.setitem(
        sys.modules,
        "app.providers.base",
        SimpleNamespace(
            get_stt=lambda: SimpleNamespace(transcribe_chunk=fake_transcribe),
            get_llm=lambda: None,
            get_tts=lambda: None,
        ),
    )
    monkeypatch.setattr("app.routers.consultations.stt_is_configured", lambda: True)
    return calls


def _live_consultation(client: TestClient) -> int:
    consultation_id = client.post(
        "/api/consultations", json={"patient_id": _new_patient_id(client)}
    ).json()["id"]
    client.post(f"/api/consultations/{consultation_id}/consent")
    return consultation_id


def test_live_audio_and_paste_push_to_websocket(
    extractor_env: tuple, stt_env: list
) -> None:
    with TestClient(app) as client:
        consultation_id = _live_consultation(client)

        with client.websocket_connect(
            f"/ws/consultations/{consultation_id}/transcript"
        ) as ws:
            assert ws.receive_json() == {"type": "status", "status": "live"}

            uploaded = client.post(
                f"/api/consultations/{consultation_id}/audio",
                data={"seq": "1", "mime": "audio/webm"},
                files={"audio": ("chunk.webm", b"fake-opus", "audio/webm")},
            )
            assert uploaded.status_code == 200
            segments = uploaded.json()
            assert len(segments) == 1
            assert "umm" in segments[0]["raw_text"]
            assert "umm" not in segments[0]["clean_text"]
            assert stt_env[0][1] == "audio/webm"
            pushed = ws.receive_json()
            assert pushed["type"] == "segment"
            assert pushed["segment"]["id"] == segments[0]["id"]

            pasted = client.post(
                f"/api/consultations/{consultation_id}/transcript/paste",
                json={
                    "text": "Doctor: Dolo 650, one tablet\nPatient: OK tha\n"
                    "unknown speaker line"
                },
            )
            assert pasted.status_code == 200
            pasted_segments = pasted.json()
            assert [s["speaker"] for s in pasted_segments] == [
                "doctor",
                "patient",
                "unknown",
            ]
            assert all(s["doctor_fixed"] for s in pasted_segments)
            assert ws.receive_json()["segment"]["id"] == pasted_segments[0]["id"]

        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        assert len(review["segments"]) == 4
        assert pushed["tags"] == []  # the STT stub text names no drug

        # The rest of the flow works from pasted segments too.
        client.post(f"/api/consultations/{consultation_id}/end")
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        )
        assert generated.status_code == 200
        assert len(generated.json()["note"]["subjective"]["symptoms"]) == 1


def test_live_audio_normalizes_codec_suffixed_mime(
    extractor_env: tuple, stt_env: list
) -> None:
    with TestClient(app) as client:
        consultation_id = _live_consultation(client)
        uploaded = client.post(
            f"/api/consultations/{consultation_id}/audio",
            data={"seq": "1", "mime": "audio/webm;codecs=opus"},
            files={"audio": ("chunk.webm", b"fake-opus", "audio/webm;codecs=opus")},
        )
        assert uploaded.status_code == 200, uploaded.text
        assert stt_env[0][1] == "audio/webm"
        assert len(uploaded.json()) == 1


def test_live_audio_requires_provider_and_consent(
    monkeypatch: pytest.MonkeyPatch, demo_env: None
) -> None:
    monkeypatch.setattr(
        "app.routers.consultations.stt_is_configured", lambda: False
    )
    with TestClient(app) as client:
        consultation_id = _live_consultation(client)
        response = client.post(
            f"/api/consultations/{consultation_id}/audio",
            data={"seq": "1"},
            files={"audio": ("chunk.webm", b"fake", "audio/webm")},
        )
        assert response.status_code == 503
        assert "use demo mode or paste transcript" in response.json()["detail"]

        no_consent = client.post(
            "/api/consultations", json={"patient_id": _new_patient_id(client)}
        ).json()["id"]
        assert client.post(
            f"/api/consultations/{no_consent}/transcript/paste",
            json={"text": "Doctor: hello"},
        ).status_code == 409


@pytest.fixture
def tts_env(monkeypatch: pytest.MonkeyPatch) -> tuple:
    """Test-local stand-in for Member C's TTS provider."""
    calls: list[tuple] = []
    state: dict[str, bool] = {"supports": True, "fail": False}

    async def fake_synthesize(text: str, language: str) -> bytes:
        calls.append((text, language))
        if state["fail"]:
            raise RuntimeError("provider down")
        return b"ID3-MOCK-AUDIO"

    monkeypatch.setitem(
        sys.modules,
        "app.providers.base",
        SimpleNamespace(
            get_tts=lambda: SimpleNamespace(
                supports=lambda lang: state["supports"], synthesize=fake_synthesize
            ),
            get_stt=lambda: None,
            get_llm=lambda: None,
        ),
    )
    monkeypatch.setattr("app.routers.audio.tts_is_configured", lambda: True)
    return calls, state


def _approved_card(client: TestClient, language: str = "hi") -> dict:
    consultation_id = _ended_demo_consultation(client)
    generated = client.post(
        f"/api/consultations/{consultation_id}/generate",
        json={"care_card_language": language},
    ).json()
    _acknowledge_open_warnings(client, consultation_id)
    assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200
    return generated


def test_audio_is_cached_and_regenerated_on_edit(
    extractor_env: tuple, tts_env: tuple
) -> None:
    from app.db import SessionLocal
    from app.models import CareCard as CareCardRow
    from app.models import Consultation as ConsultationRow
    from app.routers.audio import cache_path

    calls, _ = tts_env
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()
        card_id = generated["care_card_id"]
        # An edit before approval bumps the version; approval then pre-generates.
        card = generated["care_card"]
        card["rest"] = "Extra rest"
        edited = client.patch(
            f"/api/care-cards/{card_id}", json={"content_json": card}
        )
        assert edited.json()["version"] == 2
        _acknowledge_open_warnings(client, consultation_id)
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200
        assert len(calls) == 1  # background pre-generation
        script, language = calls[0]
        assert language == "hi"
        assert "Dolo 650" in script
        assert "morning" in script and "after food" in script and "3 days" in script
        assert "Saans lene mein dikkat" in script

        first = client.get(f"/api/care-cards/{card_id}/audio")
        assert first.status_code == 200
        assert first.headers["content-type"].startswith("audio/mpeg")
        assert first.content == b"ID3-MOCK-AUDIO"
        assert len(calls) == 1  # cache hit
        assert cache_path(card_id, 2).exists()

        # Simulate a post-approval edit by unlocking the row in the test DB;
        # the UI locks it normally. A new version must regenerate the audio.
        with SessionLocal() as session:
            row = session.get(ConsultationRow, consultation_id)
            row.status = "generated"
            session.add(row)
            session.commit()
        client.patch(
            f"/api/care-cards/{card_id}",
            json={"content_json": {**card, "rest": "Even more rest"}},
        )
        with SessionLocal() as session:
            row = session.get(ConsultationRow, consultation_id)
            row.status = "approved"
            session.add(row)
            session.commit()
        second = client.get(f"/api/care-cards/{card_id}/audio")
        assert second.status_code == 200
        assert len(calls) == 2
        assert cache_path(card_id, 3).exists()
        with SessionLocal() as session:
            assert session.get(CareCardRow, card_id).audio_path.endswith("_3.mp3")


def test_audio_falls_back_when_no_key(extractor_env: tuple, monkeypatch) -> None:
    monkeypatch.setattr("app.routers.audio.tts_is_configured", lambda: False)
    with TestClient(app) as client:
        generated = _approved_card(client)
        response = client.get(f"/api/care-cards/{generated['care_card_id']}/audio")
        assert response.status_code == 503
        assert "browser voice" in response.json()["detail"]


def test_audio_unsupported_language_and_approval(extractor_env: tuple, tts_env: tuple) -> None:
    _, state = tts_env
    state["supports"] = False
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "kn"},
        ).json()
        card_id = generated["care_card_id"]
        assert client.get(f"/api/care-cards/{card_id}/audio").status_code == 409
        _acknowledge_open_warnings(client, consultation_id)
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200
        assert client.get(f"/api/care-cards/{card_id}/audio").status_code == 404


def test_tts_script_keeps_long_card_intact() -> None:
    from app.schemas import CareCard
    from app.tts_script import build_script

    card = CareCard(
        language="hi",
        greeting="नमस्ते",
        diet=["very long diet instruction " * 120],
        red_flags=["Saans lene mein dikkat ho toh turant aana"],
        follow_up="After 3 days",
    )
    script = build_script(card)
    assert len(script) > 2500
    assert script.endswith("Follow-up: After 3 days")
    assert "Warning: Saans lene mein dikkat" in script


def test_audio_provider_failure_allows_browser_fallback(
    extractor_env: tuple, tts_env: tuple
) -> None:
    _, state = tts_env
    state["fail"] = True
    with TestClient(app) as client:
        generated = _approved_card(client)
        response = client.get(f"/api/care-cards/{generated['care_card_id']}/audio")
        assert response.status_code == 503
        assert "browser voice" in response.json()["detail"]


def test_voice_added_medicine_is_unsourced_then_acknowledged(
    extractor_env: tuple,
) -> None:
    with TestClient(app) as client:
        matched = client.get(
            "/api/drugs/match", params={"query": "azithral five hundred"}
        )
        assert matched.status_code == 200
        assert matched.json()["brand"] == "Azithral 500"
        assert client.get(
            "/api/drugs/match", params={"query": "mystery syrup"}
        ).status_code == 404

        consultation_id = _ended_demo_consultation(client)
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()
        note_id, card_id = generated["note_id"], generated["care_card_id"]

        added = client.patch(
            f"/api/notes/{note_id}",
            json={
                "field_path": "plan.medicines",
                "value": {
                    "id": "med_voice",
                    "brand": "Azithral 500",
                    "generic": "Azithromycin",
                    "strength": "500 mg",
                    "dose": "1 tablet",
                    "frequency": "once daily",
                    "duration": "3 days",
                    "source": "doctor_command",
                    "source_segment_ids": [],
                },
            },
        )
        assert added.status_code == 200
        assert any(
            flag["type"] == "unsourced" and flag["related_item_id"] == "med_voice"
            for flag in added.json()["flags"]
        )
        assert not any(
            flag["type"] == "unclear_drug" for flag in added.json()["flags"]
        )

        card = generated["care_card"]
        card["medicine_schedule"].append(
            {
                "medicine_id": "med_voice",
                "name_local": "Azithral 500",
                "morning": True,
                "food": "after",
                "days": 3,
            }
        )
        card_patched = client.patch(
            f"/api/care-cards/{card_id}", json={"content_json": card}
        )
        assert not any(
            flag["type"] == "care_card_mismatch"
            for flag in card_patched.json()["flags"]
        )
        for flag in card_patched.json()["flags"]:
            client.post(
                f"/api/flags/{flag['id']}/resolve",
                json={"action": "acknowledged", "note": "doctor added by voice"},
            )
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200
        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        assert any(
            medicine["source"] == "doctor_command"
            for medicine in review["note"]["plan"]["medicines"]
        )


def test_voice_edit_timing_and_remove(extractor_env: tuple) -> None:
    calls, state = extractor_env
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        state["add_unsourced_medicine"] = True
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()
        note_id = generated["note_id"]

        timed = client.patch(
            f"/api/notes/{note_id}",
            json={
                "field_path": "plan.medicines.med1.timing",
                "value": "before food",
            },
        )
        assert timed.json()["note"]["plan"]["medicines"][0]["timing"] == "before food"

        removed = client.patch(
            f"/api/notes/{note_id}",
            json={"field_path": "plan.medicines", "value": "med2", "remove": True},
        )
        assert not any(
            flag["type"] == "unsourced" for flag in removed.json()["flags"]
        )


# --- Phase 10: robustness, ordered offline replay and error mapping ---------


def _replay_all(ws) -> list[dict]:
    """Read a demo replay up to the terminal status message."""
    messages: list[dict] = []
    while True:
        message = ws.receive_json()
        if message.get("type") == "status" and message.get("status") == "ended":
            return messages
        messages.append(message)


@pytest.mark.parametrize(
    "script_id,language",
    [("test_fever", "hi"), ("test_cough_kn", "kn")],
)
def test_full_flow_for_each_demo_script(
    extractor_env: tuple, script_id: str, language: str
) -> None:
    with TestClient(app) as client:
        created = client.post(
            "/api/consultations",
            json={"patient_id": _new_patient_id(client), "demo_script_id": script_id},
        )
        assert created.status_code == 201
        consultation_id = created.json()["id"]
        assert client.post(f"/api/consultations/{consultation_id}/consent").status_code == 200

        with client.websocket_connect(
            f"/ws/consultations/{consultation_id}/transcript"
        ) as ws:
            assert ws.receive_json() == {"type": "status", "status": "recording"}
            replayed = _replay_all(ws)
        assert len(replayed) == 3
        assert all(message["type"] == "segment" for message in replayed)
        assert [message["segment"]["seq"] for message in replayed] == [1, 2, 3]

        ended = client.post(f"/api/consultations/{consultation_id}/end")
        assert ended.status_code == 200
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": language},
        )
        assert generated.status_code == 200
        assert generated.json()["care_card"]["language"] == language

        _acknowledge_open_warnings(client, consultation_id)
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200
        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        assert review["consultation"]["status"] == "approved"
        assert review["consultation"]["detected_language"] == language
        assert review["note"]["plan"]["medicines"][0]["brand"] == "Dolo 650"
        assert client.get(
            f"/api/care-cards/{generated.json()['care_card_id']}/whatsapp-text"
        ).status_code == 200


def test_error_mapping(monkeypatch: pytest.MonkeyPatch, demo_env: None) -> None:
    with TestClient(app) as client:
        assert client.post("/api/consultations", json={"patient_id": 999}).status_code == 404
        assert client.post("/api/consultations", json={}).status_code == 422

        missing = 987654
        assert client.post(f"/api/consultations/{missing}/consent").status_code == 404
        assert client.post(f"/api/consultations/{missing}/end").status_code == 404
        assert client.post(f"/api/consultations/{missing}/generate", json={"care_card_language": "hi"}).status_code == 404
        assert client.post(f"/api/consultations/{missing}/transcript/paste", json={"text": "hello"}).status_code == 404
        assert client.get(f"/api/consultations/{missing}/review").status_code == 404

        consultation_id = client.post(
            "/api/consultations",
            json={"patient_id": _new_patient_id(client), "demo_script_id": "test_fever"},
        ).json()["id"]
        assert client.post(f"/api/consultations/{consultation_id}/generate", json={"care_card_language": "hi"}).status_code == 409
        assert client.post(f"/api/consultations/{consultation_id}/end").status_code == 409
        assert client.post(f"/api/consultations/{consultation_id}/consent").status_code == 200
        assert client.post(f"/api/consultations/{consultation_id}/consent").status_code == 409
        assert client.post(f"/api/consultations/{consultation_id}/transcript/paste", json={"text": "   "}).status_code == 422
        assert client.post(f"/api/consultations/{consultation_id}/transcript/paste", json={"text": "Doctor: ok"}).status_code == 200
        assert client.post(f"/api/consultations/{consultation_id}/end").status_code == 200
        assert client.post(f"/api/consultations/{consultation_id}/end").status_code == 409
        assert client.post(f"/api/consultations/{consultation_id}/generate", json={}).status_code == 422
        assert client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "zz"},
        ).status_code == 422

        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        segment_id = review["segments"][0]["id"]
        assert client.patch(f"/api/segments/{segment_id}", json={"speaker": "nurse"}).status_code == 422
        assert client.patch(f"/api/segments/999999", json={"speaker": "doctor"}).status_code == 404

        def missing_extractor(*_args, **_kwargs):
            raise ModuleNotFoundError("No module named 'app.pipeline.extractor'")

        # The real C extractor now ships, so simulate an unavailable provider
        # at the router's imported reference instead of deleting a module.
        monkeypatch.setattr("app.routers.notes.call_generate_soap", missing_extractor)
        unavailable = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        )
        assert unavailable.status_code == 503
        assert "Extraction provider unavailable" in unavailable.json()["detail"]


@pytest.fixture
def ordered_stt_env(monkeypatch: pytest.MonkeyPatch, demo_env: None):
    """STT stand-in whose transcript comes from the uploaded chunk bytes."""

    async def fake_transcribe(audio: bytes, mime: str, hint_lang):
        return [
            SimpleNamespace(
                speaker="doctor",
                text=audio.decode("utf-8"),
                language="hi",
                confidence=1.0,
            )
        ]

    monkeypatch.setitem(
        sys.modules,
        "app.providers.base",
        SimpleNamespace(
            get_stt=lambda: SimpleNamespace(transcribe_chunk=fake_transcribe),
            get_llm=lambda: None,
            get_tts=lambda: None,
        ),
    )
    monkeypatch.setattr("app.routers.consultations.stt_is_configured", lambda: True)


def _upload_chunk(client: TestClient, consultation_id: int, seq: int, text: str):
    return client.post(
        f"/api/consultations/{consultation_id}/audio",
        data={"seq": str(seq), "mime": "audio/webm"},
        files={"audio": ("chunk.webm", text.encode("utf-8"), "audio/webm")},
    )


def test_offline_chunks_replay_in_seq_order(ordered_stt_env: None) -> None:
    with TestClient(app) as client:
        consultation_id = _live_consultation(client)
        with client.websocket_connect(
            f"/ws/consultations/{consultation_id}/transcript"
        ) as ws:
            assert ws.receive_json() == {"type": "status", "status": "live"}

            # A later chunk arriving first is buffered, not persisted out of order.
            second = _upload_chunk(client, consultation_id, 2, "second chunk")
            assert second.status_code == 200
            assert second.json() == []

            first = _upload_chunk(client, consultation_id, 1, "first chunk")
            assert first.status_code == 200
            pushed = [ws.receive_json() for _ in range(2)]
            assert [message["segment"]["seq"] for message in pushed] == [1, 2]
            assert [message["segment"]["clean_text"] for message in pushed] == [
                "first chunk",
                "second chunk",
            ]
            assert [message["segment"]["start_ms"] for message in pushed] == [0, 5000]

            # A retry after a lost response must not duplicate the transcript.
            retry = _upload_chunk(client, consultation_id, 1, "first chunk")
            assert retry.json()[0]["id"] == first.json()[0]["id"]

        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        assert [segment["seq"] for segment in review["segments"]] == [1, 2]
        assert review["consultation"]["detected_language"] == "hi"

        assert _upload_chunk(client, consultation_id, 0, "bad").status_code == 422


def test_provider_failure_is_mapped_to_503(
    monkeypatch: pytest.MonkeyPatch, ordered_stt_env: None
) -> None:
    def broken_get_stt():
        raise RuntimeError("provider misconfigured")

    monkeypatch.setattr("app.routers.consultations.get_stt", broken_get_stt)
    with TestClient(app) as client:
        consultation_id = _live_consultation(client)
        response = _upload_chunk(client, consultation_id, 1, "hello")
        assert response.status_code == 503
        assert "use demo mode or paste transcript" in response.json()["detail"]


def test_language_gating_requires_explicit_choice(extractor_env: tuple) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        assert review["consultation"]["detected_language"] == "hi"

        assert client.post(f"/api/consultations/{consultation_id}/generate").status_code == 422
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        )
        assert generated.status_code == 200

        from sqlmodel import select

        from app.db import SessionLocal
        from app.models import AuditLog

        with SessionLocal() as session:
            entry = session.exec(
                select(AuditLog).where(
                    AuditLog.consultation_id == consultation_id,
                    AuditLog.action == "language_selected",
                )
            ).first()
        assert entry is not None
        assert entry.after == {"detected": "hi", "selected": "hi", "uncertain": True}


# --- Doctor review: missing-field worklist and manual entry ------------------


def test_review_worklist_and_manual_entry(extractor_env: tuple) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()

        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        paths = {item["path"] for item in review["missing_fields"]}
        assert "objective.vitals" in paths
        assert "objective.findings" in paths
        assert "diet" in paths  # care-card field
        assert all(item["target"] in {"note", "care_card"} for item in review["missing_fields"])

        entered = client.post(
            f"/api/consultations/{consultation_id}/manual-entry",
            json={
                "target": "note",
                "field_path": "objective.vitals",
                "value": {
                    "id": "vit_manual",
                    "name": "Temperature",
                    "value": "99",
                    "unit": "°F",
                },
            },
        )
        assert entered.status_code == 200
        payload = entered.json()
        vital = payload["note"]["objective"]["vitals"][0]
        assert vital["source"] == "doctor_manual"
        assert vital["source_segment_ids"] == []
        assert "objective.vitals" in payload["note"]["doctor_entered"]
        assert any(
            flag["type"] == "doctor_entered"
            and flag["severity"] == "info"
            and flag["related_item_id"] == "vit_manual"
            for flag in payload["flags"]
        )
        assert not any(
            flag["type"] == "unsourced" and flag["related_item_id"] == "vit_manual"
            for flag in payload["flags"]
        )
        # Approval is a separate confirmation, not part of manual entry.
        review = client.get(f"/api/consultations/{consultation_id}/review").json()
        assert review["consultation"]["status"] == "generated"
        _acknowledge_open_warnings(client, consultation_id)
        assert client.post(f"/api/consultations/{consultation_id}/approve").status_code == 200
        assert generated["note_id"] is not None


def test_manual_entry_syncs_care_card(extractor_env: tuple) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        )

        result = client.post(
            f"/api/consultations/{consultation_id}/manual-entry",
            json={
                "target": "note",
                "field_path": "plan.medicines",
                "value": {
                    "id": "med_manual",
                    "brand": "Azithral 500",
                    "dose": "1 tablet",
                    "frequency": "once daily",
                    "duration": "3 days",
                },
            },
        )
        assert result.status_code == 200
        payload = result.json()
        assert payload["care_card_synced"] is True
        card_item = next(
            item
            for item in payload["care_card"]["medicine_schedule"]
            if item["medicine_id"] == "med_manual"
        )
        assert card_item["source"] == "doctor_manual"
        assert card_item["days"] == 3
        assert not any(
            flag["type"] == "care_card_mismatch" for flag in payload["flags"]
        )
        assert client.get(f"/api/consultations/{consultation_id}/review").json()[
            "note"
        ]["doctor_entered"]


def test_manual_entry_on_card_syncs_note(extractor_env: tuple) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        )

        result = client.post(
            f"/api/consultations/{consultation_id}/manual-entry",
            json={
                "target": "care_card",
                "field_path": "medicine_schedule",
                "value": {
                    "medicine_id": "med_card",
                    "name_local": "Azithral 500",
                    "morning": True,
                },
            },
        )
        assert result.status_code == 200
        payload = result.json()
        medicine = next(
            item
            for item in payload["note"]["plan"]["medicines"]
            if item["id"] == "med_card"
        )
        assert medicine["source"] == "doctor_manual"
        assert medicine["source_segment_ids"] == []
        assert not any(
            flag["type"] == "unsourced" and flag["related_item_id"] == "med_card"
            for flag in payload["flags"]
        )
        assert not any(
            flag["type"] == "care_card_mismatch" for flag in payload["flags"]
        )


def test_manual_remedy_syncs_to_note_with_doctor_manual_provenance(
    extractor_env: tuple,
) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        )

        result = client.post(
            f"/api/consultations/{consultation_id}/manual-entry",
            json={
                "target": "care_card",
                "field_path": "diet",
                "value": "Doctor-typed warm food",
            },
        )
        assert result.status_code == 200
        payload = result.json()
        assert "Doctor-typed warm food" in payload["care_card"]["diet"]
        assert "diet" in payload["care_card"]["doctor_entered"]

        advice = next(
            item
            for item in payload["note"]["plan"]["advice"]
            if item["text"] == "Doctor-typed warm food"
        )
        assert advice["source"] == "doctor_manual"
        assert advice["source_segment_ids"] == []
        assert "plan.advice" in payload["note"]["doctor_entered"]
        assert any(
            flag["type"] == "doctor_entered" and flag["related_item_id"] == advice["id"]
            for flag in payload["flags"]
        )


def test_manual_entry_accepts_json_lists_with_provenance(extractor_env: tuple) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        )
        result = client.post(
            f"/api/consultations/{consultation_id}/manual-entry",
            json={
                "target": "note",
                "field_path": "plan.medicines",
                "value": [
                    {"id": "med_list_1", "brand": "Azithral 500", "duration": "3 days"},
                    {"id": "med_list_2", "brand": "Azithral 500", "duration": "5 days"},
                ],
            },
        )
        assert result.status_code == 200, result.text
        payload = result.json()
        medicines = [
            item
            for item in payload["note"]["plan"]["medicines"]
            if item["id"] in {"med_list_1", "med_list_2"}
        ]
        assert len(medicines) == 2
        assert all(
            item["source"] == "doctor_manual" and item["source_segment_ids"] == []
            for item in medicines
        )
        card_ids = {
            item["medicine_id"] for item in payload["care_card"]["medicine_schedule"]
        }
        assert {"med_list_1", "med_list_2"} <= card_ids


def test_card_medicine_paths_patch_and_remove(extractor_env: tuple) -> None:
    with TestClient(app) as client:
        consultation_id = _ended_demo_consultation(client)
        generated = client.post(
            f"/api/consultations/{consultation_id}/generate",
            json={"care_card_language": "hi"},
        ).json()
        card_id = generated["care_card_id"]
        medicine_id = generated["note"]["plan"]["medicines"][0]["id"]

        patched = client.patch(
            f"/api/care-cards/{card_id}",
            json={"field_path": f"medicine_schedule.{medicine_id}.days", "value": 7},
        )
        assert patched.status_code == 200, patched.text
        item = next(
            entry
            for entry in patched.json()["care_card"]["medicine_schedule"]
            if entry["medicine_id"] == medicine_id
        )
        assert item["days"] == 7

        removed = client.patch(
            f"/api/care-cards/{card_id}",
            json={
                "field_path": "medicine_schedule",
                "value": {"medicine_id": medicine_id},
                "remove": True,
            },
        )
        assert removed.status_code == 200, removed.text
        assert medicine_id not in {
            entry["medicine_id"]
            for entry in removed.json()["care_card"]["medicine_schedule"]
        }


def test_offline_tests_never_enable_live_tts() -> None:
    from app.config import settings
    from app.provider_bridge import tts_is_configured

    assert settings.tts_provider == "mock"
    assert tts_is_configured() is False
