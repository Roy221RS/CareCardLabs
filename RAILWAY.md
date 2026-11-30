# Railway deployment (test-deployment branch)

This branch is wired for a two-service Railway deployment. It does not change
`test` or `main`, and local Docker Compose still works unchanged.

> Railway's config-as-code is used here only for build/start/health settings.
> Variables, volumes, domains and service names still have to be set in the
> Railway dashboard. Railway has announced config-as-code deprecation; these
> files remain valid for existing services until 2027-01-01.

## 1. Deploy from this branch

1. Create a new Railway project → **Deploy from GitHub repo** → select
   `Roy221RS/CareCardLabs`.
2. Choose the **`test-deployment`** branch. Do not use `main` (it is still the
   initial commit) and do not use `test` for this experiment.
3. Create two services from the same repo and branch:

| Service name | Root directory | Dockerfile | Config file |
|---|---|---|---|
| `backend` | `backend` | `backend/Dockerfile` | `backend/railway.toml` |
| `frontend` | `frontend` | `frontend/Dockerfile` | `frontend/railway.toml` |

The service name **`backend` matters**: the frontend proxies to
`backend.railway.internal:8000` on Railway.

## 2. Backend variables

Set these as service variables on `backend` (Railway dashboard → Variables):

| Variable | Value |
|---|---|
| `STT_PROVIDER` | `sarvam` |
| `LLM_PROVIDER` | `gemini` |
| `TTS_PROVIDER` | `sarvam` |
| `GEMINI_API_KEY` | your Gemini key |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| `GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta` |
| `SARVAM_API_KEY` | your Sarvam key |
| `SARVAM_TTS_MODEL` | `bulbul:v3` |
| `SARVAM_TTS_PACE` | `0.9` |
| `SARVAM_TTS_SPEAKER` | empty |
| `CONFIDENCE_THRESHOLD` | `0.75` |
| `SARVAM_DIARIZE_ON_END` | `0` (recommended: avoids paid diarization on every End) |

`PORT` is injected by Railway and consumed by `backend/railway.toml`; do not
hardcode it. The backend image stays private — you do not need a public domain
for it.

## 3. Persistent volume

Attach a Railway Volume to the `backend` service mounted at **`/app/data`**.
That directory holds both `app.db` and cached audio. Without the volume, all
patients and notes disappear on the next deploy.

## 4. Frontend variables and domain

Set this variable on `frontend`:

| Variable | Value |
|---|---|
| `BACKEND_UPSTREAM` | `backend.railway.internal:8000` |

`PORT` is injected by Railway; `frontend/nginx.conf` is rendered at container
start with that value, so the target port should follow automatically. If
Railway asks for a target port, use the value of `PORT`.

Generate a **public domain** on `frontend` only. Keep the backend private.
All browser traffic goes to the frontend domain; `/api`, `/ws`, `/docs`,
`/redoc` and `/openapi.json` are proxied by nginx to the backend.

## 5. API keys and other users

- Keys live only in Railway backend variables. They are not in the repo
  (`.env` is gitignored) and are not in the frontend JavaScript bundle.
- The browser never receives the keys. It calls your own domain, and the
  backend attaches the keys when it calls Gemini/Sarvam.
- Anyone who can reach the public domain can spend **your** provider quota —
  the app has no login or rate limiting. Put the domain behind Cloudflare
  Access or another access gate before sharing it. Use separate/limited
  provider keys for this test deployment if possible.

## 6. Verify

1. `curl https://<frontend-domain>/api/health` → `{"status":"ok"}`
2. Open the frontend domain, add a patient, run a **Demo** consultation →
   Generate → Review → Approve.
3. Try a **Live** consultation and allow microphone permission (HTTPS is a
   secure context, so the browser will offer it).
4. Redeploy once and confirm the patient/note still exists (proves the volume).

## 7. Local development

Nothing changed for local use: `docker compose up --build` still serves the app
on `http://localhost:3000`, with nginx listening on 80 and proxying to
`backend:8000`, because those are the defaults baked into the image.
