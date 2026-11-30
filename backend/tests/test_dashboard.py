"""Phase A0: dashboard list endpoints expose only stored backend rows."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.db import SessionLocal
from app.main import app
from app.models import CareCard as CareCardRow
from app.models import Consultation as ConsultationRow
from app.models import Note as NoteRow


def _cleanup_dashboard_rows(consultation_id: int) -> None:
    with SessionLocal() as session:
        for note in session.exec(
            select(NoteRow).where(NoteRow.consultation_id == consultation_id)
        ).all():
            session.delete(note)
        for card in session.exec(
            select(CareCardRow).where(CareCardRow.consultation_id == consultation_id)
        ).all():
            session.delete(card)
        consultation = session.get(ConsultationRow, consultation_id)
        if consultation is not None:
            session.delete(consultation)
        session.commit()


def test_consultations_and_clinical_notes_lists(patient_id: int) -> None:
    with TestClient(app) as client:
        created = client.post(
            "/api/consultations",
            json={"patient_id": patient_id},
        )
        assert created.status_code == 201
        consultation_id = created.json()["id"]

        try:
            with SessionLocal() as session:
                session.add(
                    NoteRow(
                        consultation_id=consultation_id,
                        soap_json={"subjective": {}, "objective": {}},
                        status="draft",
                        version=2,
                    )
                )
                session.add(
                    CareCardRow(
                        consultation_id=consultation_id,
                        language="hi",
                        content_json={"language": "hi", "medicine_schedule": []},
                        status="draft",
                        version=3,
                    )
                )
                session.commit()

            consultations = client.get("/api/consultations")
            assert consultations.status_code == 200
            rows = consultations.json()
            assert any(row["id"] == consultation_id for row in rows)
            assert rows[0]["id"] == consultation_id

            notes = client.get("/api/clinical-notes")
            assert notes.status_code == 200
            note_rows = notes.json()
            row = next(
                item
                for item in note_rows
                if item["consultation_id"] == consultation_id
            )
            assert row["patient_id"] == patient_id
            assert row["note_version"] == 2
            assert row["note_status"] == "draft"
            assert row["care_card_version"] == 3
            assert row["care_card_language"] == "hi"
            assert row["approved_at"] is None
        finally:
            _cleanup_dashboard_rows(consultation_id)


def test_clinical_notes_list_is_empty_without_notes(patient_id: int) -> None:
    with TestClient(app) as client:
        created = client.post(
            "/api/consultations",
            json={"patient_id": patient_id},
        )
        assert created.status_code == 201
        consultation_id = created.json()["id"]
        try:
            rows = client.get("/api/clinical-notes").json()
            assert all(
                row["consultation_id"] != consultation_id for row in rows
            )
        finally:
            _cleanup_dashboard_rows(consultation_id)
