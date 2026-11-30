# TriageLabs

**Bilingual OPD voice co-pilot for doctors.**

TriageLabs turns a doctor-patient consultation into a structured SOAP note and a
patient-readable care card. It is built for busy outpatient clinics where the
doctor should be looking at the patient, not retyping the visit into a computer.

This repository is the **CareCard Labs** prototype; the running app is branded
TriageLabs.

> **Prototype notice**
> This is a demonstration project, not a medical device. Use synthetic patients
> and synthetic conversations only. Do not enter real patient data.

---

## Contents

- [What it does](#what-it-does)
- [Feature highlights](#feature-highlights)
- [Architecture](#architecture)
- [Quick start with Docker](#quick-start-with-docker)
- [Five-minute demo walkthrough](#five-minute-demo-walkthrough)
- [Using the app](#using-the-app)
- [Demo scripts](#demo-scripts)
- [Configuration](#configuration)
- [Local development](#local-development)
- [Data, reset and cleanup](#data-reset-and-cleanup)
- [API](#api)
- [Tests](#tests)
- [Project structure](#project-structure)
- [Troubleshooting](#troubleshooting)
- [Safety and limitations](#safety-and-limitations)

---

## What it does

1. The doctor starts a consultation and accepts the consent prompt.
2. The consultation is captured from a demo replay, the microphone, or a pasted
   transcript.
3. Speech is transcribed, code-mixed turns are cleaned, and speakers are labelled
   doctor or patient.
4. The backend extracts a SOAP note and links every symptom, vital, medicine,
   lab order and advice item back to the transcript line that supports it.
5. The doctor reviews the note, fixes missing information, resolves safety flags,
   and explicitly approves it.
6. After approval, the doctor can print the EMR note, print the patient care card,
   or open a WhatsApp share link.

The clinical note stays in English. The patient care card can be generated in
**English, Hindi or Kannada**.

---

## Feature highlights

- **Consent-gated recording** — capture never starts until consent is accepted.
- **Three capture paths** — scripted demo replay, live microphone, or pasted
  dictation with `Doctor:` / `Patient:` prefixes.
- **Evidence-first extraction** — derived items carry source segment IDs, and the
  review screen can highlight the supporting transcript line.
- **Honest missing data** — the extractor does not invent a diagnosis, lab test or
  follow-up. Missing fields stay `null`, `[]` or "Not stated" and appear in a
  missing-information worklist for the doctor to fill.
- **Doctor-entered provenance** — values typed during review are marked as doctor
  entered, not as audio-derived.
- **Safety checks** — allergy conflicts, duplicate salts, paediatric dose ranges,
  low-confidence segments and unsourced items.
- **Inline medicine editing** — edit a medicine directly under its row in the plan
  table.
- **Bilingual care card** — English, Hindi and Kannada patient instructions.
- **Review and approval** — blocking issues must be resolved before approval.
- **Approved notes are read-only** — use **Reopen for editing** to make further
  changes.
- **Local-first storage** — SQLite, local audio and a browser cache. External
  providers are only called when configured.

---

## Architecture

```text
Browser
  |
  |  http://localhost:3000
  v
nginx (frontend container)
  |-- /              -> React single-page app
  |-- /api, /docs    -> FastAPI backend
  `-- /ws            -> WebSocket transcript stream
                              |
                              v
                        FastAPI backend
                          |-- SQLite database
                          |-- demo replay engine
                          |-- STT / LLM / TTS providers
                          `-- safety and sourcing pipeline
```

The frontend and backend share one origin through nginx, so there is no CORS or
API base URL to configure in Docker.

---

## Quick start with Docker

This is the recommended way to run the project.

### Prerequisites

- **Docker Desktop** with **Docker Compose v2**
- Port **3000** free on the host

No `.env` file, API key or local Python/Node installation is required for the
zero-key demo.

### Start

```bash
git clone <repository-url>
cd CareCardLabs
docker compose up --build
```

On Windows PowerShell the same command works from the repository root.

Wait until both services are running:

```text
triagelabs-backend-1    Up
triagelabs-frontend-1   Up    0.0.0.0:3000->80/tcp
```

### Open

| URL | Purpose |
| --- | --- |
| <http://localhost:3000> | The OPD app |
| <http://localhost:3000/api/health> | Backend health check |
| <http://localhost:3000/docs> | Interactive API documentation |

### Stop

```bash
docker compose down
```

This stops the containers but keeps the database volume. Use
`docker compose down -v` only when you want to delete all patients,
consultations and notes.

---

## Five-minute demo walkthrough

### 1. Add a patient

Open **Patients** and choose **Add patient**.

Only the name is required. Age, weight, allergies and active medicines are
optional; leave a field empty when it was not stated. The app does not seed a
demo patient, so always add one before starting.

For the allergy demo, add `penicillin` to the patient's allergies. For the
duplicate-salt demo, add `Dolo 650` to the active medicines.

### 2. Start a scripted consultation

Open **Overview** and use the **Demo controls** card:

1. Select the patient.
2. Turn on **Demo mode**.
3. Select a **Demo script**. `hinglish_complete_soap` is the best full demo.
4. Pick the **intended card language**.
5. Press **Start consultation** and accept consent.

The transcript streams in real time. It is clearly marked as a demo script in
the consultation header.

> Wait until the final turn appears before pressing **End Consultation**.
> Ending early stops the replay and the later turns, including advice and
> follow-up, never reach the note.

### 3. End and generate

Press **End Consultation**. Choose the care-card language and press
**Generate Notes**.

The backend runs extraction, care-card assembly, sourcing checks and safety
checks. When generation finishes, open the review screen.

### 4. Review the note

On **Review** you can:

- inspect the transcript and click a source link to jump to the supporting line;
- edit the SOAP note;
- edit a medicine inline under its row;
- fill any missing fields from the worklist;
- resolve or acknowledge safety flags;
- switch the care-card language and regenerate.

### 5. Approve and share

When no blocking issue remains, press **Review and approve**, then confirm.
Approved notes are read-only. From the approval bar you can:

- **Export EMR (PDF)**
- **Export Care Card (PDF)**
- **Share on WhatsApp** — opens a prefilled `wa.me` link; nothing is sent until
  you open it.

Use **Reopen for editing** if an approved note needs a change.

---

## Using the app

### Overview

The home page shows clinic status, recent activity, the consultation starter and
the demo controls. It is also where you choose the intended care-card language
before starting.

### Patients

Add and edit patients. Blank clinical values stay "Not stated"; nothing is
inferred from age, weight or previous records. Start a consultation directly from
a patient card.

### Consultations

The consultation queue lists active and completed visits. Open a consultation to
see the live transcript, speaker labels, spoken-value tags and the dictation
pane.

### Review

The review screen is the main workspace:

- **Transcript** — the source of truth for every extracted item.
- **SOAP editor** — subjective, objective, assessment and plan.
- **Care card preview** — patient-facing content in the selected language.
- **Missing information** — fields the conversation did not cover.
- **Safety checks** — blocking and non-blocking issues.
- **Approval** — explicit confirmation before outputs are unlocked.

Speaker labels can be corrected from the transcript. Corrected labels are stored
as doctor fixes.

### Clinical Notes

A list of generated notes with their consultation, patient and approval status.

### Settings

Browser-only preferences:

- default care-card language;
- default demo script;
- mute spoken confirmation;
- prefer browser text-to-speech;
- reset local demo state.

Clinical rules are not configurable here.

---

## Demo scripts

Scripts live in `backend/data/demo_scripts/`. They replay through the same
pipeline as live audio.

| Script ID | Turns | What it demonstrates |
| --- | --- | --- |
| `hinglish_complete_soap` | 12 | Complete SOAP coverage: symptoms, history, vitals, findings, diagnosis, labs, two medicines, diet, rest, hydration, red flags and follow-up |
| `kanglish_complete_soap` | 12 | The same complete SOAP coverage in Kanglish with English medicine instructions |
| `hinglish_fever_penicillin` | 7 | Fever with a penicillin allergy, a spoken self-correction in the dose, and a low-confidence patient turn |
| `kanglish_child_fever` | 6 | Kannada/English child fever with a low-confidence turn |
| `hinglish_duplicate_paracetamol` | 6 | Headache and fever with Dolo 650; useful for duplicate-salt checks when the patient already has paracetamol on file |

### Adding a demo script

1. Add a JSON file to `backend/data/demo_scripts/` using the same shape.
2. Add or update the matching mock fixture so no-key extraction can produce a
   complete note.
3. Rebuild the backend image and, if the existing Docker volume already contains
   the old script list, reset the volume or copy the new file into the container.

---

## Configuration

All configuration is read from environment variables. Docker Compose supplies
safe defaults, so the app starts without a `.env` file.

### Zero-key mode

The default setup is:

```env
STT_PROVIDER=mock
LLM_PROVIDER=mock
TTS_PROVIDER=browser
```

In this mode:

- demo scripts and pasted transcripts work;
- extraction is deterministic and makes no external calls;
- text-to-speech uses the browser;
- live microphone transcription is unavailable and returns a clear
  "key not set" message.

This is enough to explore the full review and approval workflow.

### Real providers

Copy `.env.example` to `.env` at the repository root and fill only the providers
you want to use.

Example: Gemini for extraction plus Sarvam for speech and TTS.

```env
STT_PROVIDER=sarvam
SARVAM_API_KEY=your_sarvam_key
SARVAM_DIARIZE_ON_END=1

LLM_PROVIDER=gemini
GEMINI_API_KEY=your_google_ai_studio_key
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_TIMEOUT=60

TTS_PROVIDER=sarvam
SARVAM_TTS_MODEL=bulbul:v3
SARVAM_TTS_PACE=0.9
```

Restart the stack after changing `.env`:

```bash
docker compose up -d --force-recreate backend
```

### Provider options

| Variable | Values | Default |
| --- | --- | --- |
| `STT_PROVIDER` | `mock`, `sarvam`, `deepgram` | `mock` |
| `LLM_PROVIDER` | `mock`, `gemini`, `openai_compat` | `mock` |
| `TTS_PROVIDER` | `sarvam`, `browser`, `mock` | `browser` in Docker |
| `CONFIDENCE_THRESHOLD` | `0.0`–`1.0` | `0.75` |

`LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` are used by the
OpenAI-compatible provider. `GEMINI_BASE_URL` can stay blank.

> `.env` is gitignored. Never commit API keys.

### Live microphone requirements

- A configured STT provider key (`SARVAM_API_KEY` or `DEEPGRAM_API_KEY`).
- A secure browser context: `http://localhost` works; a remote host needs HTTPS.
- Browser microphone permission.

If you do not have a key, use the demo replay or paste a transcript into the
dictation pane. Lines beginning with `Doctor:`, `Patient:`, `D:` or `P:` set the
speaker.

---

## Local development

### Backend

Requires **Python 3.11**.

```bash
cd backend
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Health check: <http://localhost:8000/api/health>

The backend reads the repository-root `.env` when it exists. Real environment
variables take priority.

### Frontend

Requires **Node.js 20.19+ or 22.12+**.

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` and `/ws` to the backend on
port 8000.

### Both together

On macOS/Linux with `make`:

```bash
make dev
```

On Windows, run the backend and frontend in two terminals.

---

## Data, reset and cleanup

### Docker

- Database and demo scripts live in the `triagelabs_carecard-data` volume.
- Uploaded audio is stored under the backend data directory.
- `docker compose down` keeps the volume.
- `docker compose down -v` deletes all patients, consultations, notes and audio.

Full reset:

```bash
docker compose down -v
docker compose up --build
```

### Local development

- SQLite database: `backend/data/app.db`
- Demo scripts: `backend/data/demo_scripts/`
- Audio: `backend/data/audio/`

Delete `backend/data/app.db` to start with an empty database.

### Browser state

The frontend keeps preferences in `localStorage` and queued audio in IndexedDB.

To clear queued audio, run this in the browser console on
<http://localhost:3000>:

```js
indexedDB.deleteDatabase("carecardlabs-offline");
location.reload();
```

**Settings → Reset local demo state** clears the browser preferences.

---

## API

Interactive documentation: <http://localhost:3000/docs>

Common endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health check |
| `GET` | `/api/demo/scripts` | List demo scripts |
| `GET` | `/api/patients` | List patients |
| `POST` | `/api/patients` | Create a patient |
| `POST` | `/api/consultations` | Start a consultation |
| `POST` | `/api/consultations/{id}/consent` | Record consent |
| `POST` | `/api/consultations/{id}/end` | End consultation and diarize |
| `POST` | `/api/consultations/{id}/generate` | Generate note and care card |
| `GET` | `/api/consultations/{id}/review` | Load the review payload |
| `POST` | `/api/consultations/{id}/approve` | Approve the note |
| `POST` | `/api/consultations/{id}/reopen` | Reopen an approved note |
| `GET` | `/api/care-cards/{id}/whatsapp-text` | Build the share message |

---

## Tests

### Backend

```bash
cd backend

# macOS / Linux
.venv/bin/python -m pytest

# Windows PowerShell
.venv\Scripts\python.exe -m pytest
```

### Frontend

```bash
cd frontend
npm test -- --run
npm run build
```

`npm run build` runs the TypeScript build and the production Vite build.

---

## Project structure

```text
CareCardLabs/
|-- backend/
|   |-- app/
|   |   |-- main.py              FastAPI entry point
|   |   |-- config.py            Environment-driven settings
|   |   |-- models.py            SQLModel tables
|   |   |-- schemas.py           API schemas
|   |   |-- routers/             REST and WebSocket routes
|   |   |-- pipeline/            Transcript cleanup, extraction, sourcing, safety
|   |   |-- providers/           STT, LLM and TTS adapters
|   |   `-- safety/              Allergy, duplicate, dose and confidence checks
|   |-- data/
|   |   |-- demo_scripts/        Scripted consultations
|   |   `-- drugs.json           Drug reference data
|   |-- tests/
|   |-- Dockerfile
|   `-- requirements.txt
|-- frontend/
|   |-- src/
|   |   |-- pages/               Overview, Patients, Consultation, Review, ...
|   |   |-- components/          SOAP editor, care card, approval bar, dialogs
|   |   |-- audio/               Recorder, offline queue, waveform
|   |   `-- api/                 API client and hooks
|   |-- nginx.conf               Static app plus `/api` and `/ws` proxy
|   |-- Dockerfile
|   `-- package.json
|-- shared/
|   `-- fixtures/                Mock extraction fixtures
|-- docker-compose.yml
|-- .env.example
|-- Makefile
`-- README.md
```

---

## Troubleshooting

### Port 3000 is already in use

Another process or an older Compose project may still hold the port.

```bash
docker compose ps
docker compose -p carecardlabs down
```

Then start again. To use a different host port, edit `docker-compose.yml`:

```yaml
ports:
  - "3001:80"
```

The app is then at <http://localhost:3001>.

### The page shows a default server page

Confirm you are opening port **3000**, not the backend port directly. The
frontend container serves the built app on port 80 and Compose maps it to 3000.

Check:

```bash
curl http://localhost:3000/api/health
```

It should return `{"status":"ok"}`.

### The demo note is empty

- Confirm the demo replay reached its final turn before **End Consultation**.
- Rebuild the backend after changing demo scripts or mock fixtures:
  ```bash
  docker compose build --no-cache backend
  docker compose up -d
  ```
- If an existing volume keeps old scripts, reset it with
  `docker compose down -v` and start again.
- With `LLM_PROVIDER=mock`, a custom script needs a matching mock fixture;
  otherwise the mock provider returns an empty note.
- With `LLM_PROVIDER=gemini`, check the key and model name in `.env`.

### Live microphone does not transcribe

- Set `STT_PROVIDER` and the matching API key.
- Use `http://localhost` or HTTPS; remote plain HTTP blocks microphone access.
- Allow microphone permission in the browser.
- Check `/docs` and the backend logs for provider errors.

### Old queued audio appears after a reset

Clear the browser IndexedDB database:

```js
indexedDB.deleteDatabase("carecardlabs-offline");
location.reload();
```

Then hard-refresh with `Ctrl + F5`.

### Docker credentials error on Windows

If Docker reports `docker-credential-desktop` not found, open Docker Desktop
once and retry from a terminal where Docker is on `PATH`. Adding
`C:\Program Files\Docker\Docker\resources\bin` to `PATH` for the session also
works.

---

## Safety and limitations

- **Not a medical device.** The prototype is for demonstration and evaluation.
- **No real patient data.** Use synthetic names and conversations only.
- **No invented clinical facts.** Missing values remain empty and are surfaced
  for the doctor to complete.
- **Doctor approval is required.** Outputs are locked until the doctor approves.
- **No authentication or multi-tenancy.** This is a single-clinic demo.
- **External providers are optional.** When configured, audio or text may leave
  the local machine according to that provider's terms.
- **Live speech quality depends on the STT provider.** Code-mixed Hinglish and
  Kanglish are best-effort.
- **WhatsApp sharing is a prefilled link.** The app does not send messages
  automatically.
