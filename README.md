# CareCardLabs

Bilingual OPD Voice Co-Pilot — see `plan .md` for the build plan and `backend/backend_plan.md` for the Member B roadmap.

## Run locally

Backend (Python 3.11 recommended):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Health check: `curl http://localhost:8000/api/health` → `{"status":"ok"}`.

Frontend (Member A owns `frontend/`):

```bash
cd frontend
npm install
npm run dev
```

From the repo root, `make dev` runs both servers together; `make test` runs the backend tests.

## Tests

```bash
cd backend && python -m pytest
```

## Configuration

Copy `.env.example` to `.env` and fill keys only for real providers. The default mock setup needs no keys and is enough for the full demo.
