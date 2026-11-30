# Frontend ↔ Backend Integration Handoff

This file is for the frontend owner (Member A). It describes the current backend contract and the rules that must be preserved in the UI.

Source of truth:
- `backend/app/schemas.py`
- FastAPI OpenAPI: `http://localhost:8000/openapi.json`
- Voice parser README: `frontend/src/voice/README.md`

Contract source: the current working tree plus the generated `frontend/src/types.ts`. Regenerate with `cd frontend && npm run gen:types`.

---

## 1. Ground rules

- Backend API base: `http://localhost:8000/api`
- WebSocket base: `ws://localhost:8000/ws`
- Dev server (`5173`) and preview server (`3000`) proxy `/api` and `/ws` to `http://localhost:8000`; CORS allows `http://localhost:5173`. Docker serves the frontend on `3000` and proxies through nginx, so no CORS change is needed.
- Backend runs in mock mode with no API keys. `.env` is gitignored; never commit or print keys.
- Startup seeds no patients. Patients are entered in the UI; `GET /api/patients` lists only doctor-entered records (`is_demo = false`). Any legacy fixture row is clinical-neutral and hidden from the pick list.
- Do not hardcode patient names, allergies, medicines, vitals, diagnoses, or remedies in the UI.
- Missing clinical values render as `null`, `[]`, or `"Not stated"`.
- Every medicine, vital, and advice item must carry provenance. Manual values use `source: "doctor_manual"`.
- Approval is a separate explicit confirmation step. Voice text `"approve"` only opens the review/confirmation UI.

---

## 2. Quick start

Backend:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
python -m uvicorn app.main:app --reload --port 8000
```

Health check:

```bash
curl http://localhost:8000/api/health
# {"status":"ok"}
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Tests:

```bash
cd backend && python -m pytest
cd frontend && npm test
```

The Vitest scaffold is present (`npm test` runs 36 tests). Voice parser tests need no backend or API keys.

---

## 3. Consultation lifecycle

```ts
// 1. Patients
GET /api/patients

// 2. Demo scripts, optional
GET /api/demo/scripts

// 3. Create consultation
POST /api/consultations
{ "patient_id": 1, "demo_script_id": "hinglish_fever_penicillin" }

// 4. Consent (consultation status becomes "recording")
POST /api/consultations/{consultationId}/consent

// 5. Open WebSocket AFTER consent, before replay/audio
ws://localhost:8000/ws/consultations/{consultationId}/transcript

// 6a. Live audio chunks while recording
POST /api/consultations/{consultationId}/audio
multipart: seq, audio, mime?
// The browser recorder uploads PCM WAV chunks. They merge losslessly for
// batch diarization; codec parameters are stripped from any MIME type.

// 6b. Or typed/dictated transcript fallback
POST /api/consultations/{consultationId}/transcript/paste
{ "text": "Doctor: ...\nPatient: ..." }

// 7. End consultation. The UI sends diarize=true; a batch job relabels and
// splits mixed speaker turns before SOAP generation.
POST /api/consultations/{consultationId}/end?diarize=true

// 8. Generate notes + care card. Language is mandatory.
POST /api/consultations/{consultationId}/generate
{ "care_card_language": "hi" | "kn" | "en" }

// 9. Review, edit, manually fill gaps
GET /api/consultations/{consultationId}/review

// 10. Resolve all open flags before approval
POST /api/flags/{flagId}/resolve
{ "action": "acknowledged", "note": "confirmed by doctor" }

// 11. Final approval, separate explicit user action
POST /api/consultations/{consultationId}/approve
```

Notes:
- `/generate` requires consultation status `ended` or `generated` and at least one usable transcript segment.
- `care_card_language` is always required by the request schema.
- Demo script IDs are listed by `GET /api/demo/scripts`.
- Audio chunks are buffered by `seq`, so retrying a chunk does not duplicate its segment.
- Transcript paste lines prefixed with `Doctor:`/`Patient:` get that speaker; unprefixed lines become `unknown`.

---

## 4. Endpoint reference

### Patients and demo

| Method | Path | Body | Purpose |
|---|---|---|---|
| `GET` | `/api/patients` | — | List doctor-entered patients. Startup seeds none. |
| `GET` | `/api/patients/{patient_id}` | — | One patient. |
| `GET` | `/api/demo/scripts` | — | Available demo script IDs and segment counts. |

### Consultation and transcript

| Method | Path | Body | Purpose |
|---|---|---|---|
| `POST` | `/api/consultations` | `{ patient_id, demo_script_id? }` | Create consultation. |
| `POST` | `/api/consultations/{id}/consent` | — | Start recording. |
| `POST` | `/api/consultations/{id}/end` | query: `diarize?`, `doctor_speaker?` | End consultation. `diarize=true` runs batch speaker diarization and splits mixed turns. |
| `POST` | `/api/consultations/{id}/audio` | multipart: `seq`, `audio`, `mime?` | Live STT chunk ingest. |
| `POST` | `/api/consultations/{id}/transcript/paste` | `{ text }` | Typed/dictated transcript fallback. |
| `PATCH` | `/api/segments/{segment_id}` | `{ speaker?, text?, doctor_fixed? }` | Doctor correction. Allowed speakers: `doctor`, `patient`, `unknown`. |

### Generation, review, approval

| Method | Path | Body | Purpose |
|---|---|---|---|
| `POST` | `/api/consultations/{id}/generate` | `{ care_card_language }` | Generate SOAP note and care card. |
| `GET` | `/api/consultations/{id}/review` | — | Full review payload. |
| `PATCH` | `/api/notes/{note_id}` | `{ soap_json? }` or `{ field_path, value, remove? }` | Edit note. |
| `PATCH` | `/api/care-cards/{card_id}` | `{ content_json? }` or `{ field_path, value, remove? }` | Edit card. |
| `POST` | `/api/consultations/{id}/manual-entry` | `{ target, field_path, value }` | Fill an empty field with explicit provenance. |
| `POST` | `/api/flags/{flag_id}/resolve` | `{ action, note? }` | Resolve or acknowledge a safety flag. |
| `POST` | `/api/consultations/{id}/approve` | — | Final approval. Fails while `block`/`warn` flags are open; `info` flags are advisory. |
| `POST` | `/api/consultations/{id}/reopen` | — | Explicitly unlock an approved note/card for further edits. Audited. |

### Outputs

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/care-cards/{card_id}/audio` | TTS audio. Returns `409` before approval. |
| `GET` | `/api/care-cards/{card_id}/whatsapp-text` | WhatsApp text. Requires approval. |
| `GET` | `/api/drugs/match?query=...` | Resolve spoken brand names to the drug catalog. |

---

## 5. WebSocket events

Connect to:

```text
/ws/consultations/{consultation_id}/transcript
```

Expected messages:

```json
{ "type": "status", "status": "recording" }
```

Live sessions emit `{"type":"status","status":"live"}` instead; demo replay uses `recording`, then `ended`.

```json
{
  "type": "segment",
  "segment": {
    "id": 1,
    "seq": 1,
    "speaker": "patient",
    "raw_text": "...",
    "clean_text": "...",
    "language": "mixed",
    "confidence": 0.93,
    "flagged": false,
    "doctor_fixed": false,
    "tags": []
  },
  "tags": []
}
```

```json
{ "type": "status", "status": "ended" }
```

Low-confidence segments may arrive with `flagged: true` and a tag of kind `unclear_audio`. The doctor can fix them with `PATCH /api/segments/{segment_id}`. Changing `speaker` or `text` sets `doctor_fixed: true`, making the segment usable for extraction.

Speaker inference rule: any turn containing `doctor` or `doc` is treated as the patient addressing the doctor. Batch diarization uses the same rule to pick the doctor speaker ID; ambiguous turns stay `unknown` until the doctor relabels them.

---

## 6. Review and manual entry

`GET /api/consultations/{id}/review` returns:

```ts
{
  consultation, patient, note_id, care_card_id,
  note, care_card, flags, segments,
  missing_fields: Array<{
    path: string
    label: string
    kind: string
    target: "note" | "care_card"
  }>
}
```

`missing_fields` paths are UI worklist paths, not clinical data.

Examples:

- `subjective.chief_complaint`
- `objective.vitals`
- `plan.medicines`
- `plan.advice`
- `diet`
- `rest`
- `hydration`
- `red_flags`
- `follow_up`

Manual entry examples:

```http
POST /api/consultations/{consultationId}/manual-entry
```

```json
{
  "target": "care_card",
  "field_path": "diet",
  "value": "Doctor-typed warm food"
}
```

```json
{
  "target": "note",
  "field_path": "plan.advice",
  "value": {
    "id": "adv_manual_diet",
    "text": "Doctor-typed warm food",
    "category": "diet"
  }
}
```

Backend automatically tags new manual items with:

```json
{
  "source": "doctor_manual",
  "source_segment_ids": []
}
```

Manual note/card edits sync to the counterpart. Approval remains a separate call.

---

## 7. Care-card rules

- Medicine names, doses, timings, and day counts come only from the SOAP note.
- Non-drug remedies come only from `plan.advice` with either:
  - `source_segment_ids` pointing to transcript segments, or
  - `source: "doctor_manual"`.
- Gemini may only rephrase sourced advice; it may not invent remedies.
- If no remedy was spoken, `diet`, `rest`, `hydration`, `red_flags`, and `follow_up` stay empty for doctor manual entry.
- Greeting is built in backend code. Frontend must not inject patient names.
- Unsourced medicines, vitals, and advice raise blocking flags.
- Manual entries raise informational `doctor_entered` flags, not `unsourced` flags.

---

## 8. Voice integration

Import from `frontend/src/voice/commands.ts`:

```ts
import {
  parseCommand,
  describeAction,
  VOICE_HINTS,
  type VoiceAction,
} from "./voice/commands";
```

Usage:

```ts
const action = parseCommand(spokenText, { recording: isRecording });
if (action) {
  setChip({ text: describeAction(action), action }); // ✓ / ✕
}
// Apply `action` only AFTER the doctor accepts the chip.
```

Rules:

- `parseCommand()` returns `null` while recording.
- Show `describeAction(action)` in a confirmation chip.
- Apply the action only after the doctor accepts the chip.
- `start_consultation` has no `patientName`; use the patient id from the API.
- `add_medicine` carries `source: "doctor_command"`; show a “Doctor added” badge.
- `"approve"` returns `open_approval`; it must never call `/approve` directly.

Action mapping:

| Voice action | Frontend behavior |
|---|---|
| `start_consultation` | Create consultation using patient id from API. |
| `generate_notes` / `generate_card` | POST `/generate` with selected language. |
| `change_timing`, `remove_medicine`, `add_medicine` | Patch note/card after confirmation. |
| `open_approval` | Open review/confirmation UI. Do not call approve yet. |
| `acknowledge`, `confirm_value`, `confirm_medicine` | UI confirmation helpers only. |
| `play_card` | Browser TTS or audio endpoint after approval. |
| `share_whatsapp` | Call `/care-cards/{id}/whatsapp-text` after approval. |
| `export_pdf` | Frontend export action after approval. |

`frontend/src/voice/` is Member C-owned. Coordinate before editing those files.

---

## 9. Status and error handling

| Status | Meaning |
|---|---|
| `409` on `/generate` | Consultation not ended, or no usable transcript. |
| `409` on `/approve` | Open flags still exist. Resolve/acknowledge first. |
| `409` on `/care-cards/{id}/audio` | Card not approved yet. |
| `503` on `/audio` | No STT provider configured; use demo mode or paste transcript. |
| `502` on `/audio` with `Invalid file type` | Stale chunk with codec-suffixed MIME; stale browser chunks are discarded on load. |
| Transcript still shows `unknown` speakers | Batch diarization needs `SARVAM_API_KEY`, WAV chunks, and `diarize=true` on `/end`. The doctor can still relabel turns with `PATCH /api/segments/{id}`. |
| `404` | Missing patient, consultation, note, card, segment, or flag. |
| `422` | Invalid body or field path. |

---

## 10. Types

Generate frontend types from FastAPI OpenAPI if your scaffold allows:

```bash
npx openapi-typescript http://localhost:8000/openapi.json -o src/types/api.ts
```

Otherwise mirror `backend/app/schemas.py` manually. That file is the source of truth.

---

## 11. Acceptance checklist

- Demo flow works with no API keys.
- No synthetic patient names anywhere in UI.
- Empty clinical values render as “Not stated”.
- Every medicine, vital, and advice shows provenance or “Doctor entered”.
- No voice command executes during recording.
- “Approve” only opens confirmation; final approval is separate.
- Care card contains no model-invented remedies.
- Manual entry can fill every empty note/card field.
- Approval is blocked until flags are resolved.
