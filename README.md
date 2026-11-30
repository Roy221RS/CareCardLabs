# TriageLabs

TriageLabs is a bilingual OPD voice co-pilot for doctors. See `new_plan.md` for the build plan and `backend/backend_plan.md` for the Member B roadmap.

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

Open `http://localhost:3000` for the OPD app. The same origin proxies `/api`,
`/ws` and `/docs` to the backend, so no `.env` file or API keys are needed.
Speech and TTS features return a clear "key not set" message until a provider key
is supplied; the rest of the demo works without keys.

The Compose project is named `triagelabs`, so `docker compose ps` shows
`triagelabs-backend-1` and `triagelabs-frontend-1`.

There is no seeded demo patient. Open **Patients → Add patient**, enter only the
details you were given, then start the consultation from that card. Blank
clinical fields render as “Not stated”. Older demo rows from previous builds are
hidden from the pick list but remain readable for existing consultations.

## Tests

```bash
cd backend && .venv/bin/python -m pytest
cd frontend && npm test -- --run && npm run build
cd frontend && npm run gen:types
```

## Configuration

Copy `.env.example` to `.env` at the repo root and fill keys only for real providers. The default mock setup needs no keys and is enough for the full demo. `.env` is gitignored.

Verified Gemini + Sarvam TTS setup:

```env
STT_PROVIDER=mock
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_google_ai_studio_key
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_BASE_URL=
TTS_PROVIDER=sarvam
SARVAM_API_KEY=your_sarvam_key
SARVAM_TTS_MODEL=bulbul:v3
```

`GEMINI_BASE_URL` can stay blank; the backend defaults to `https://generativelanguage.googleapis.com/v1beta`. The OpenAI-compatible `LLM_*` variables are unused when `LLM_PROVIDER=gemini`. `STT_PROVIDER=mock` means demo replay or pasted transcript supplies the consultation text; live microphone transcription is not enabled in this setup.

After editing `.env`, recreate the backend container:

```bash
docker compose up -d --force-recreate backend
```
