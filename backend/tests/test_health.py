from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_only_neutral_patient_is_seeded() -> None:
    with TestClient(app) as client:
        patients = client.get("/api/patients")
        assert patients.status_code == 200
        assert len(patients.json()) == 1
        patient = patients.json()[0]
        assert patient["name"] == "Patient"
        assert patient["allergies"] == []
        assert patient["active_medicines"] == []
        assert patient["age_years"] is None
        assert patient["weight_kg"] is None
        assert client.get(f"/api/patients/{patient['id']}").status_code == 200
        assert client.get("/api/patients/999").status_code == 404
