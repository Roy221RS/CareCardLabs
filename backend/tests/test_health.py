from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_patients_are_seeded_and_served() -> None:
    with TestClient(app) as client:
        patients = client.get("/api/patients")
        assert patients.status_code == 200
        assert len(patients.json()) == 4
        ramesh = next(p for p in patients.json() if p["name"] == "Ramesh Kumar")
        assert ramesh["allergies"] == ["penicillin"]
        assert client.get(f"/api/patients/{ramesh['id']}").status_code == 200
        assert client.get("/api/patients/999").status_code == 404
