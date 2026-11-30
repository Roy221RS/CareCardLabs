"""Doctor-entered patient records replace the old seeded demo patient."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.db import SessionLocal
from app.main import app
from app.models import Patient as PatientRow


def _create(client: TestClient, **overrides: object) -> dict:
    payload: dict = {
        "name": "New Patient",
        "preferred_language": "hi",
    }
    payload.update(overrides)
    response = client.post("/api/patients", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_create_patient_with_only_a_name() -> None:
    with TestClient(app) as client:
        patient = _create(client)

        assert patient["name"] == "New Patient"
        assert patient["preferred_language"] == "hi"
        assert patient["age_years"] is None
        assert patient["weight_kg"] is None
        assert patient["sex"] is None
        assert patient["phone"] is None
        assert patient["allergies"] == []
        assert patient["active_medicines"] == []
        assert patient["is_synthetic"] is True
        assert patient["is_demo"] is False
        assert client.get(f"/api/patients/{patient['id']}").json() == patient


def test_create_patient_cleans_entered_values() -> None:
    with TestClient(app) as client:
        patient = _create(
            client,
            name="  Another Patient  ",
            age_years=42,
            weight_kg=68.5,
            sex="female",
            phone="+91 90000 00009",
            allergies=[" Penicillin ", "", "Penicillin"],
            active_medicines=[" Metformin ", "Aspirin"],
        )

        assert patient["name"] == "Another Patient"
        assert patient["allergies"] == ["Penicillin"]
        assert patient["active_medicines"] == ["Metformin", "Aspirin"]
        assert patient["phone"] == "+91 90000 00009"


def test_patient_validation_rejects_bad_values() -> None:
    with TestClient(app) as client:
        assert client.post("/api/patients", json={"name": "   "}).status_code == 422
        assert (
            client.post(
                "/api/patients",
                json={"name": "Bad language", "preferred_language": "fr"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/patients", json={"name": "Bad phone", "phone": "not-a-number"}
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/patients", json={"name": "Bad age", "age_years": 200}
            ).status_code
            == 422
        )


def test_server_owned_flags_cannot_be_set_by_the_client() -> None:
    with TestClient(app) as client:
        patient = _create(
            client,
            is_synthetic=False,
            is_demo=True,
        )

        assert patient["is_synthetic"] is True
        assert patient["is_demo"] is False


def test_update_patient() -> None:
    with TestClient(app) as client:
        patient = _create(client)
        patient_id = patient["id"]

        patched = client.patch(
            f"/api/patients/{patient_id}",
            json={
                "name": "Renamed Patient",
                "age_years": 43,
                "allergies": [" Sulfa "],
                "is_demo": True,
                "is_synthetic": False,
            },
        )
        assert patched.status_code == 200, patched.text
        updated = patched.json()
        assert updated["name"] == "Renamed Patient"
        assert updated["age_years"] == 43
        assert updated["allergies"] == ["Sulfa"]
        assert updated["is_demo"] is False
        assert updated["is_synthetic"] is True

        assert client.patch("/api/patients/9999", json={"name": "Missing"}).status_code == 404


def test_legacy_demo_patients_are_hidden_but_still_readable() -> None:
    with SessionLocal() as session:
        legacy = PatientRow(name="Old Demo Patient", preferred_language="en", is_demo=True)
        session.add(legacy)
        session.commit()
        legacy_id = int(legacy.id)

    with TestClient(app) as client:
        listed = client.get("/api/patients").json()
        assert all(row["id"] != legacy_id for row in listed)

        fetched = client.get(f"/api/patients/{legacy_id}")
        assert fetched.status_code == 200
        assert fetched.json()["is_demo"] is True
