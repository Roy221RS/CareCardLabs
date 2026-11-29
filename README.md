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

## One-command demo (Docker)

No `.env` file or API keys are needed:

```bash
docker compose up --build
```

Open `http://localhost:3000/docs` for the API, or `http://localhost:3000/api/health`
for the health check. Host port 3000 maps to the backend on 8000. Speech and TTS
features return a clear "key not set" message until a provider key is supplied;
the rest of the demo works without keys. Member A's frontend will take port 3000
when it lands.

## Tests

```bash
cd backend && python -m pytest
```

## Configuration

Copy `.env.example` to `.env` and fill keys only for real providers. The default mock setup needs no keys and is enough for the full demo.
