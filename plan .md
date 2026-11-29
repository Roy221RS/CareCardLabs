# Bilingual OPD Voice Co-Pilot — Build Plan & Architecture

> One conversation, two outputs: an English SOAP note for the doctor and a spoken, mother-tongue Patient Care Card for the patient — never shared until the doctor approves.

This document is the single source of truth for building the prototype. It is written so a coding agent can follow it phase by phase. **Complete phases in order. Do not start a phase until the previous phase's acceptance criteria pass.**

---

## 0. Instructions for the coding agent

1. Follow the phases in Section 9 in order. After each phase, run the app and the tests, and check every acceptance criterion.
2. Use exactly the stack, folder structure, schemas and endpoint names given here. If something is ambiguous, choose the simplest option and leave a `// DECISION:` (or `# DECISION:`) comment explaining it.
3. **The app must run end to end with no API keys**, using the mock providers and demo mode. Real providers are optional add-ons switched on by environment variables.
4. **Never let the LLM decide safety.** The LLM only extracts structured data. All safety checks are deterministic code in `backend/app/safety/`.
5. **Never invent clinical data.** Anything not in the transcript becomes `"Not stated"` (or `null` in JSON). Every extracted medicine and vital must carry `source_segment_ids`.
6. Use synthetic patients only. No real patient data anywhere, including test fixtures.
7. Keep commits small: one commit per completed task group, with a clear message.
8. WhatsApp sharing uses only a prefilled click-to-chat link (`https://wa.me/<number>?text=<encoded>`). Do not integrate the WhatsApp Business API.
9. Do not add authentication. A single hard-coded doctor ("Dr. Demo") is enough.
10. Drug reference values in the dictionary are **demo values only** and must be labelled as such in the UI ("Demo reference data — not for clinical use").
11. Three people build this in parallel. Section 14 says who owns which files. **Only edit files owned by the person you are working for**, and never change a shared contract file (Section 14.2) without being told to.
12. **Voice is the primary input** (hackathon rule). Every main action in the app must be possible by voice, not only by mouse — see Section 7. Typing and clicking stay as backups.

---

## 1. Problem

- OPD doctors see ~40–60 patients a day and split attention between listening, examining and documenting.
- Patients — especially elderly ones — often leave with English prescriptions they can't read.
- Indian consultations are code-mixed (Hinglish, Kanglish), noisy, and full of brand-name drugs that generic speech-to-text misspells.

## 2. USP

1. **The patient is a user too.** A Hindi/Kannada Patient Care Card with audio playback, WhatsApp delivery and a printable take-home copy — not just a doctor's note.
2. **Built for real Indian OPDs.** Code-mixed speech, Indian drug brands (Dolo 650, Pan-D, Augmentin), filler removal, self-correction detection.
3. **Safe by design, provably.** Every medicine and vital links back to the exact spoken sentence. Nothing is guessed, nothing unsourced survives, nothing leaves the screen without doctor approval.

## 3. Users and languages

| | |
|---|---|
| Primary user | OPD doctor, 40–60 patients/day |
| Secondary user | Patient, often elderly, limited English |
| Languages | Hindi (`hi`), Kannada (`kn`), English (`en`), incl. Hinglish and Kanglish |
| Language choice | Auto-detect by default; doctor can override before generating the care card |

---

## 4. Tech stack (fixed)

| Layer | Choice |
|---|---|
| Frontend | React 18 + Vite + TypeScript + Tailwind CSS |
| Frontend state | Zustand (one store per screen area) |
| Frontend data fetching | Plain `fetch` wrapped in `src/api/client.ts` |
| Backend | Python 3.11 + FastAPI + Uvicorn |
| ORM / DB | SQLModel on SQLite (`backend/data/app.db`) |
| Validation | Pydantic v2 models (shared shapes mirrored in `frontend/src/types.ts`) |
| Real-time transcript | WebSocket `/ws/consultations/{id}/transcript` |
| Offline audio buffer | IndexedDB via `idb` package |
| PDF export | Browser print-to-PDF with print CSS (renders Hindi/Kannada correctly; avoids Indic font-shaping issues in server PDF libraries) |
| Fonts | Noto Sans, Noto Sans Devanagari, Noto Sans Kannada (Google Fonts) |
| Tests | `pytest` (backend), `vitest` (frontend logic) |

---

## 5. Repository structure

```
opd-copilot/
├── README.md                     # how to run, env vars, demo steps
├── plan.md                       # this file
├── .env.example
├── .github/workflows/ci.yml      # pytest + vitest + contract check on every PR
├── shared/
│   └── fixtures/                 # frozen sample API responses (Section 14.2)
│       ├── patients.json
│       ├── segments_hinglish_fever_penicillin.json
│       ├── review_hinglish_fever_penicillin.json
│       └── extraction_hinglish_fever_penicillin.json
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py               # FastAPI app, CORS, router registration
│   │   ├── config.py             # env vars, provider selection
│   │   ├── db.py                 # engine, session, create_all
│   │   ├── models.py             # SQLModel tables
│   │   ├── schemas.py            # Pydantic request/response + extraction schemas
│   │   ├── seed.py               # synthetic patients
│   │   ├── routers/
│   │   │   ├── patients.py
│   │   │   ├── consultations.py
│   │   │   ├── notes.py
│   │   │   ├── demo.py
│   │   │   └── ws.py
│   │   ├── providers/
│   │   │   ├── base.py           # STTProvider, LLMProvider, TTSProvider protocols
│   │   │   ├── stt_mock.py
│   │   │   ├── stt_sarvam.py
│   │   │   ├── stt_deepgram.py
│   │   │   ├── llm_mock.py       # deterministic extraction for demo scripts
│   │   │   ├── llm_openai_compat.py
│   │   │   ├── tts_mock.py
│   │   │   └── tts_sarvam.py
│   │   ├── pipeline/
│   │   │   ├── cleanup.py        # filler removal
│   │   │   ├── corrections.py    # self-correction detection
│   │   │   ├── drug_matcher.py   # dictionary + fuzzy matching
│   │   │   ├── extractor.py      # calls LLM, validates JSON, retries
│   │   │   ├── sourcing.py       # source-span verification
│   │   │   └── prompts/
│   │   │       ├── extract_soap.md
│   │   │       └── care_card.md
│   │   ├── safety/
│   │   │   ├── engine.py         # runs all checks, returns flags
│   │   │   ├── allergy.py
│   │   │   ├── duplicate_salt.py
│   │   │   ├── paediatric_dose.py
│   │   │   ├── unclear_drug.py
│   │   │   ├── unsourced.py
│   │   │   └── low_confidence.py
│   │   └── audit.py
│   ├── data/
│   │   ├── drugs.json            # Indian drug dictionary (demo values)
│   │   ├── demo_scripts/
│   │   │   ├── hinglish_fever_penicillin.json
│   │   │   ├── kanglish_child_fever.json
│   │   │   └── hinglish_duplicate_paracetamol.json
│   │   └── app.db                # created at runtime (gitignored)
│   └── tests/
│       ├── test_cleanup.py
│       ├── test_corrections.py
│       ├── test_drug_matcher.py
│       ├── test_safety.py
│       ├── test_sourcing.py
│       └── test_api_flow.py
└── frontend/
    ├── package.json
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx               # routes: / (patients), /consult/:id, /review/:id
        ├── types.ts              # GENERATED from backend OpenAPI — do not hand-edit
        ├── api/client.ts
        ├── api/fixtures.ts       # serves shared/fixtures when VITE_USE_FIXTURES=true
        ├── lib/whatsapp.ts       # builds the wa.me link and message text
        ├── stores/
        │   ├── consultationStore.ts
        │   └── reviewStore.ts
        ├── audio/
        │   ├── recorder.ts       # MediaRecorder, chunking
        │   ├── offlineQueue.ts   # IndexedDB buffer + resume
        │   └── waveform.ts
        ├── voice/
        │   └── commands.ts       # post-consultation voice command parser
        ├── pages/
        │   ├── PatientPicker.tsx
        │   ├── Consultation.tsx
        │   └── Review.tsx
        ├── components/
        │   ├── ConsentDialog.tsx
        │   ├── LiveTranscript.tsx
        │   ├── TagSidePanel.tsx
        │   ├── SoapEditor.tsx
        │   ├── MedicineTable.tsx
        │   ├── CareCardPreview.tsx
        │   ├── SafetyPanel.tsx
        │   ├── UnclearPrompt.tsx
        │   ├── ApproveBar.tsx
        │   ├── LanguagePicker.tsx
        │   └── PrintView.tsx
        └── styles/print.css
```

---

## 6. System architecture

### 6.1 Data flow

```
 Mic / Demo script
        │  audio chunks (or scripted segments)
        ▼
 STT provider ──► transcript_segments (speaker, text, lang, confidence)
        │                │
        │                ├─► cleanup.py  (fillers removed, raw text kept)
        │                ├─► corrections.py (self-corrections tagged)
        │                ├─► drug_matcher.py (brand names normalised)
        │                └─► WebSocket ──► Live transcript + silent tag panel
        ▼
 "Generate Notes"
        │  usable segments only (confidence ≥ 0.75 or doctor-fixed)
        ▼
 LLM provider (structured JSON) ──► extractor.py validates against schema
        │
        ▼
 sourcing.py  — every medicine/vital must cite real segment IDs whose text supports it
        │
        ▼
 safety/engine.py — deterministic flags
        │
        ▼
 Review screen (3 panels + safety panel) ──► doctor edits ──► audit_log
        │
        ▼
 Approve (locked until no open blocking flags) ──► PDF export (EMR + care card) + TTS audio
```

### 6.2 Provider interfaces (`providers/base.py`)

```python
class STTSegment(BaseModel):
    speaker: Literal["doctor", "patient", "unknown"]
    text: str
    language: Literal["hi", "kn", "en", "mixed"]
    confidence: float          # 0..1
    start_ms: int
    end_ms: int

class STTProvider(Protocol):
    async def transcribe_chunk(self, audio: bytes, mime: str, hint_lang: str | None) -> list[STTSegment]: ...

class LLMProvider(Protocol):
    async def extract(self, system_prompt: str, user_payload: dict, json_schema: dict) -> dict: ...

class TTSProvider(Protocol):
    def supports(self, language: str) -> bool: ...
    async def synthesize(self, text: str, language: str) -> bytes: ...   # returns audio/mpeg or audio/wav
```

Selection in `config.py` by env vars:

```
STT_PROVIDER=mock|sarvam|deepgram      (default mock)
LLM_PROVIDER=mock|openai_compat        (default mock)
LLM_BASE_URL=...  LLM_API_KEY=...  LLM_MODEL=...
TTS_PROVIDER=sarvam|browser|mock       (default sarvam if SARVAM_API_KEY is set, else browser)
SARVAM_API_KEY=...  DEEPGRAM_API_KEY=...
SARVAM_TTS_MODEL=bulbul:v3             (or bulbul:v4-flash — speaker names differ per model)
SARVAM_TTS_SPEAKER=                    (blank = model default; pick one female + one male voice after listening tests)
SARVAM_TTS_PACE=0.9                    (slightly slower for elderly patients)
CONFIDENCE_THRESHOLD=0.75
```

- `llm_mock.py` returns hand-written, correct extraction JSON for each demo script (keyed by script ID), so the full flow works offline and deterministically.
- If the STT provider does not return speaker labels, label all segments `unknown` and rely on one-tap relabel in the UI.
- If TTS is unavailable for a language, the frontend hides the Play audio button.
- **TTS: Sarvam (Bulbul)** is the chosen provider — it supports Hindi (`hi-IN`), Kannada (`kn-IN`) and English (`en-IN`). Browser `speechSynthesis` is the fallback when there is no key or the API fails.
- The hackathon allows any speech engine inside the app. Default plan: Sarvam (built for Indian languages and code-mixing) for the consultation, Deepgram or Whisper as alternatives, and the browser Web Speech API as a fallback.

### 6.3 Database tables (`models.py`)

| Table | Columns |
|---|---|
| `patient` | id, name, age_years, weight_kg, sex, phone (E.164, fictional), preferred_language, allergies (JSON list), active_medicines (JSON list), is_synthetic (always true) |
| `consultation` | id, patient_id, status (`consent_pending`, `recording`, `ended`, `generated`, `approved`), care_card_language (`hi`/`kn`/`en`/null), detected_language, consent_given_at, started_at, ended_at, approved_at, demo_script_id (nullable) |
| `transcript_segment` | id, consultation_id, seq, speaker, raw_text, clean_text, language, confidence, start_ms, end_ms, flagged (bool), flag_reason, doctor_fixed (bool), corrections (JSON) |
| `note` | id, consultation_id, soap_json (JSON), status (`draft`/`approved`), version, updated_at |
| `care_card` | id, consultation_id, language, content_json (JSON), audio_path (nullable), status |
| `safety_flag` | id, consultation_id, type, severity (`block`/`warn`), message, related_item_id, status (`open`/`resolved`/`acknowledged`), resolution_note |
| `audit_log` | id, consultation_id, actor, action, field_path, before (JSON), after (JSON), timestamp |

### 6.4 Extraction JSON schema (`schemas.py`)

Every clinical item carries `source_segment_ids`. Missing values are `null` and rendered as "Not stated".

```json
{
  "subjective": {
    "chief_complaint": "Fever and body ache",
    "symptoms": [
      {"id": "sym1", "name": "Fever", "duration": "3 days", "source_segment_ids": [1]}
    ],
    "history_notes": null
  },
  "objective": {
    "vitals": [
      {"id": "vit1", "name": "Temperature", "value": "101", "unit": "°F", "source_segment_ids": [3]}
    ],
    "findings": []
  },
  "assessment": {
    "provisional_diagnosis": "Viral fever",
    "icd10_suggested": {"code": "B34.9", "label": "Viral infection, unspecified", "is_suggestion": true},
    "source_segment_ids": [5]
  },
  "plan": {
    "medicines": [
      {
        "id": "med1",
        "brand": "Dolo 650",
        "generic": "Paracetamol",
        "strength": "650 mg",
        "dose": "1 tablet",
        "frequency": "thrice daily",
        "timing": "after food",
        "duration": "3 days",
        "corrected": {"field": "frequency", "previous": "twice daily", "final": "thrice daily"},
        "source_segment_ids": [5, 6]
      }
    ],
    "lab_orders": [],
    "follow_up": "After 3 days if fever persists",
    "advice": ["Drink plenty of water", "Rest"]
  },
  "missing_fields": ["objective.findings", "plan.lab_orders"]
}
```

Care card JSON (generated from the approved-shape SOAP JSON, not from raw transcript):

```json
{
  "language": "hi",
  "greeting": "…",
  "medicine_schedule": [
    {"medicine_id": "med1", "name_local": "डोलो 650", "morning": true, "afternoon": true, "night": true,
     "food": "after", "days": 3, "instruction_local": "…"}
  ],
  "diet": ["…"],
  "rest": "…",
  "hydration": "…",
  "red_flags": ["…"],
  "follow_up": "…"
}
```

Rules:
- Medicine names keep the brand in Latin script next to the local script, e.g. "डोलो 650 (Dolo 650)", so the pharmacist can read it.
- Numbers (doses, days) are taken from SOAP JSON by code and inserted into the card, not re-generated by the LLM. A check compares card schedule vs SOAP medicines and flags any mismatch.

### 6.5 API endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/patients` | List synthetic patients |
| GET | `/api/patients/{id}` | Patient detail |
| POST | `/api/consultations` | Body `{patient_id, demo_script_id?}` → creates consultation |
| POST | `/api/consultations/{id}/consent` | Records consent, status → `recording` |
| POST | `/api/consultations/{id}/audio` | Multipart audio chunk + `seq` → returns new segments |
| POST | `/api/consultations/{id}/transcript/paste` | Body `{text}` fallback, split into segments |
| PATCH | `/api/segments/{id}` | Relabel speaker, edit text, mark fixed |
| POST | `/api/consultations/{id}/end` | Status → `ended` |
| POST | `/api/consultations/{id}/generate` | Body `{care_card_language}` → runs extraction, sourcing, safety; returns note, care card, flags |
| GET | `/api/consultations/{id}/review` | Note + care card + flags + segments |
| PATCH | `/api/notes/{id}` | Edit SOAP JSON (writes audit log, re-runs safety) |
| PATCH | `/api/care-cards/{id}` | Edit care card (writes audit log, re-runs mismatch check) |
| POST | `/api/flags/{id}/resolve` | Body `{action: "resolved"|"acknowledged", note}` |
| POST | `/api/consultations/{id}/approve` | 409 if any `block` flag is open; else status → `approved` |
| GET | `/api/care-cards/{id}/audio` | TTS audio (404 if unsupported language) |
| GET | `/api/care-cards/{id}/whatsapp-text` | 409 unless approved; returns `{phone, text}` — the care card as a plain-text WhatsApp message in the patient's language |
| GET | `/api/demo/scripts` | List demo scripts |
| WS | `/ws/consultations/{id}/transcript` | Pushes segments and tags as they arrive (demo or live) |

### 6.6 Safety engine (`safety/`)

All checks are pure functions: `check(note, patient, segments, drugs) -> list[Flag]`.

| Check | Rule | Severity |
|---|---|---|
| `allergy` | Medicine's drug class or generic matches a patient allergy (e.g. penicillin allergy vs Augmentin = amoxicillin + clavulanate, class penicillin) | block |
| `duplicate_salt` | Two medicines (or a new medicine + an active medicine) share an active ingredient (Dolo 650 + Crocin = paracetamol) | block |
| `paediatric_dose` | Patient age < 12 and weight known: compute mg/kg per dose and per day from strength × dose × frequency; outside the dictionary's demo range → flag | block |
| `unclear_drug` | Drug name did not match dictionary above fuzzy threshold, or matched multiple candidates | block |
| `unsourced` | Medicine or vital has empty `source_segment_ids`, or cited segments don't contain the drug name/value (after normalisation) | block |
| `low_confidence` | A cited segment has confidence < threshold and is not doctor-fixed | block |
| `correction` | Item has a `corrected` field not yet confirmed by the doctor | warn |
| `care_card_mismatch` | Care card schedule differs from SOAP medicines | block |
| `missing_core` | Missing dose, frequency or duration on any medicine | warn |

Approve is disabled while any `block` flag is `open`. `warn` flags must be `acknowledged` (one click).

### 6.7 Speech pipeline details

- **Filler removal (`cleanup.py`):** remove standalone tokens: `um, uh, hmm, matlab, haan haan, accha, like, you know, aa, ennu` (keep a configurable list). Keep `raw_text`; store result in `clean_text`.
- **Self-correction (`corrections.py`):** detect patterns like `X… no, Y`, `X, sorry Y`, `X nahi Y`, `X alla Y` (Kannada), `make that Y`. Output `{field_guess, previous, final, span}`. Keep the final value and tag `corrected`.
- **Drug matching (`drug_matcher.py`):** normalise (lowercase, strip punctuation, collapse spaces, number words → digits: "six fifty" → "650"), then exact alias match, then fuzzy match (`rapidfuzz`, ratio ≥ 85). Return `{brand, generic_salts, strength, score, candidates}`.
- **Language detection:** use STT-provided language; if a consultation has mixed or uncertain language, require the doctor to pick the care card language before generating.

### 6.8 Drug dictionary (`data/drugs.json`) — demo values

```json
[
  {"brand": "Dolo 650", "aliases": ["dolo", "dolo six fifty", "dollo"], "salts": ["paracetamol"],
   "strength_mg": 650, "form": "tablet", "class": "analgesic-antipyretic",
   "paediatric_mg_per_kg_per_dose": [10, 15], "max_doses_per_day": 4},
  {"brand": "Crocin", "aliases": ["crosin", "crocin advance"], "salts": ["paracetamol"],
   "strength_mg": 500, "form": "tablet", "class": "analgesic-antipyretic",
   "paediatric_mg_per_kg_per_dose": [10, 15], "max_doses_per_day": 4},
  {"brand": "Augmentin 625", "aliases": ["augmentin", "augmenten"], "salts": ["amoxicillin", "clavulanic acid"],
   "strength_mg": 625, "form": "tablet", "class": "penicillin"},
  {"brand": "Pan-D", "aliases": ["pan d", "pand", "pan dee"], "salts": ["pantoprazole", "domperidone"],
   "form": "capsule", "class": "ppi-prokinetic"},
  {"brand": "Telma 40", "aliases": ["telma", "telma forty"], "salts": ["telmisartan"],
   "strength_mg": 40, "form": "tablet", "class": "arb"},
  {"brand": "Azithral 500", "aliases": ["azithral", "azithral five hundred"], "salts": ["azithromycin"],
   "strength_mg": 500, "form": "tablet", "class": "macrolide"},
  {"brand": "Calpol 250 Suspension", "aliases": ["calpol", "calpol syrup"], "salts": ["paracetamol"],
   "strength_mg_per_5ml": 250, "form": "suspension", "class": "analgesic-antipyretic",
   "paediatric_mg_per_kg_per_dose": [10, 15], "max_doses_per_day": 4}
]
```

### 6.9 Synthetic patients (`seed.py`)

| Name | Age | Weight | Language | Allergies | Active medicines | Triggers |
|---|---|---|---|---|---|---|
| Ramesh Kumar | 62 | 70 kg | hi | penicillin | Telma 40 | Allergy flag (Augmentin) |
| Ananya Gowda | 6 | 20 kg | kn | none | none | Paediatric dose check |
| Lakshmi Devi | 55 | 60 kg | hi | none | Crocin | Duplicate-salt flag (Dolo 650) |
| Arjun Rao | 30 | 72 kg | en | none | none | Clean happy path |

Give each patient a fictional phone number in the `+91 90000 0000X` range. The doctor can change the number in the share dialog before sending.

### 6.10 Demo scripts (`data/demo_scripts/*.json`)

Format:

```json
{
  "id": "hinglish_fever_penicillin",
  "patient_name": "Ramesh Kumar",
  "language": "hi",
  "segments": [
    {"speaker": "patient", "text": "Doctor, umm, mujhe teen din se fever hai aur body pain bhi ho raha hai.", "language": "mixed", "confidence": 0.93, "delay_ms": 1500},
    {"speaker": "doctor", "text": "Any cough or cold? Temperature kitna tha?", "language": "mixed", "confidence": 0.95, "delay_ms": 1800},
    {"speaker": "patient", "text": "Halka cough hai. Kal raat 101 tha.", "language": "mixed", "confidence": 0.62, "delay_ms": 1600},
    {"speaker": "doctor", "text": "Likely viral fever, with throat infection. Augmentin 625, one tablet twice daily after food for five days.", "language": "en", "confidence": 0.94, "delay_ms": 2200},
    {"speaker": "doctor", "text": "And Dolo 650, one tablet after food, twice... no, thrice daily for three days.", "language": "en", "confidence": 0.91, "delay_ms": 2000},
    {"speaker": "doctor", "text": "Paani zyada piyo, rest karo. Agar saans lene mein dikkat ho toh turant aana.", "language": "hi", "confidence": 0.9, "delay_ms": 1800}
  ]
}
```

Each script must deliberately include: code-mixing, one filler, one self-correction, one low-confidence segment (< 0.75), and at least one safety trigger matching its patient. The Kannada script uses Kanglish (e.g. "Magu ge eradu dina inda jwara ide").

### 6.11 Screens

**PatientPicker (`/`)** — cards for synthetic patients (age, weight, allergies, active meds), language selector, "Start Consultation", and a "Demo mode" toggle with script dropdown.

**Consultation (`/consult/:id`)** — consent dialog first. Then: "Listening to consultation…", waveform, live transcript (Doctor/Patient chips, tap to relabel, amber background for unclear audio), silent tag side panel (symptoms, duration, vitals, medicines), "End Consultation", then "Generate Notes" with care card language picker.

**Review (`/review/:id`)** — three panels:

```
┌────────────────────┬──────────────────────┬──────────────┐
│ Transcript         │ SOAP note (editable) │ Patient care │
│ Doctor / Patient   │ S / O / A / P        │ card preview │
│ amber = unclear    │ medicine table       │ (phone-size) │
│ highlight = source │ "Not stated" chips   │ + Play audio │
├────────────────────┴──────────────────────┴──────────────┤
│ Safety panel: allergy · duplicate salt · dose · unclear  │
│                    [ Approve — locked until resolved ]   │
└──────────────────────────────────────────────────────────┘
```

- Clicking any medicine, vital, symptom or diagnosis scrolls to and highlights its source segments.
- Clicking a flag scrolls to the related item.
- After approval: "Export EMR (PDF)" and "Export Care Card (PDF)" buttons open `PrintView` and call `window.print()`.
- After approval: "Send on WhatsApp" opens a dialog showing the patient's number (editable) and the message preview, then opens the `wa.me` link in a new tab.
- Footer label: "Demo reference data — not for clinical use".

### 6.12 Dictation pane (works with Wispr Flow)

A focused text box on the Consultation screen ("Dictate transcript"), available as an alternative input mode. Any OS-level dictation tool — including the **Wispr Flow desktop app** — can dictate straight into it. Lines beginning "Doctor:" / "Patient:" (or "D:" / "P:") set the speaker; otherwise the speaker is `unknown` and can be relabelled. "Use this transcript" sends the text to `POST /api/consultations/{id}/transcript/paste`, and the rest of the flow is identical. This replaces the plain paste fallback and lets you show Wispr Flow working inside the product.

---

## 7. Voice rules

- **During the consultation the app is silent.** It listens, transcribes and tags; it never interrupts and never acts on commands.
- **Voice commands never run while a consultation is being recorded.** They work before recording (patient picker) and after "End Consultation" (review screen), while the doctor holds a "Hold to command" button or the spacebar (push-to-talk).
- **Every main action has a voice command.** Buttons remain as a backup, and each button shows its spoken command as a hint (e.g. "🎙 'approve'").
- **Approval is always deliberate** — a tap, or the spoken command "approve" followed by an on-screen confirmation.

Supported commands (`voice/commands.ts`, regex/keyword parser, English + simple Hindi/Kannada variants):

| Command example | Action |
|---|---|
| "generate card in Kannada" / "Kannada mein card banao" | Regenerate care card in that language |
| "change Dolo to after food" | Update timing for the matched medicine |
| "remove Augmentin" | Remove medicine (audited) |
| "add Azithral 500 once daily for three days" | Add medicine via drug matcher (flagged `unsourced` → must be acknowledged as doctor-added) |
| "play card" | Play TTS |
| "approve" | Open approval confirmation |
| "start consultation for Ramesh" / "demo mode" | Patient picker: select patient and start (consent still shown) |
| "generate notes" | Run generation |
| "next issue" / "acknowledge" / "confirm" | Move through the safety panel; acknowledge a warning; confirm the selected value |
| "confirm thrice daily" / "it was Dolo 650" | Resolve a correction or unclear-drug prompt |
| "send on WhatsApp" / "export PDF" | Sharing actions (after approval only) |

"End consultation" stays a button, because commands are off while recording.

Doctor-added items get `source: "doctor_command"` instead of transcript segments and show a "Doctor added" badge.

---

## 8. Error handling

| Situation | Behaviour |
|---|---|
| Noise / overlap / confidence < 0.75 | Segment marked amber "Unclear audio", excluded from extraction until fixed (Confirm / Edit / Re-record) |
| Unclear drug name | Prompt "Medicine name unclear. Did you say Dolo 650?" with Confirm / Edit / Re-record |
| Dose changed mid-sentence | Show both values, preselect the later one, require confirmation |
| Language uncertain | Doctor must pick hi/kn/en before care card generation; never translate on a guess |
| Missing info | "Not stated" — never invent vitals, diagnoses or prescriptions |
| Internet loss | Save audio chunks to IndexedDB, show "Offline – recording saved", auto-upload in order on reconnect |
| Mic denied / unavailable | Show browser fix instructions + the dictation pane (Section 6.12) |
| TTS unavailable for language | Hide Play audio, show text only |
| LLM returns invalid JSON | Retry once with the validation error appended; then show "Could not generate notes — retry" (never show partial clinical output) |

---

## 9. Build phases

Each phase lists tasks and **acceptance criteria (AC)**. All ACs must pass before moving on.

### Phase 0 — Scaffolding

- Create the repo structure in Section 5.
- Backend: FastAPI app with `/api/health`, CORS for `http://localhost:5173`, SQLModel + SQLite, `create_all` on startup.
- Frontend: Vite + React + TS + Tailwind, routes for the three pages (placeholders), Noto fonts loaded.
- `.env.example` with all variables from 6.2; README with run commands.
- Root scripts: `make dev` (or `npm run dev` at root via `concurrently`) runs both.

**AC**
- `GET /api/health` returns `{"status":"ok"}`.
- Frontend loads at `localhost:5173` and shows the three routes.
- `pytest` and `vitest` run (even with zero real tests).

### Phase 1 — Data layer, seed data, drug dictionary

- Implement all tables in 6.3.
- `seed.py` inserts the four patients in 6.9 if the table is empty.
- Add `drugs.json` (6.8) and a loader with an in-memory index.
- Implement `drug_matcher.py` with normalisation, alias and fuzzy matching.
- Endpoints: `GET /api/patients`, `GET /api/patients/{id}`.
- PatientPicker page lists patients from the API.

**AC**
- Patient cards render with allergies and active medicines.
- `test_drug_matcher.py`: "dolo six fifty" → Dolo 650; "augmenten" → Augmentin 625; "pan dee" → Pan-D; an unknown word → no match.

### Phase 2 — Consultation flow + demo mode transcript

- Endpoints: create consultation, consent, end, demo script list.
- Write the three demo scripts (6.10).
- WebSocket `/ws/consultations/{id}/transcript`: in demo mode, the server replays script segments with their `delay_ms`, running each through `cleanup.py`, `corrections.py` and `drug_matcher.py`, saving to `transcript_segment`, then pushing `{segment, tags}`.
- Consultation page: consent dialog → listening state → animated waveform (fake in demo mode) → live transcript with speaker chips and amber unclear segments → tag side panel → End Consultation.
- One-tap speaker relabel (`PATCH /api/segments/{id}`).

**AC**
- Selecting a demo script plays the whole consultation into the live transcript with realistic timing.
- Fillers disappear from displayed text (raw text still stored).
- The self-correction segment shows a "corrected" tag with both values.
- The low-confidence segment is amber.
- Recording cannot start until consent is accepted.
- `test_cleanup.py` and `test_corrections.py` pass (≥ 5 cases each, incl. Hindi and Kannada patterns).

### Phase 3 — Extraction pipeline

- Write prompts `extract_soap.md` and `care_card.md`. The SOAP prompt must: use only provided segments; cite `source_segment_ids`; return `null` for anything not stated; mark ICD-10 as a suggestion; never add medicines not spoken.
- `llm_mock.py`: return correct, hand-written JSON for each demo script.
- `llm_openai_compat.py`: call any OpenAI-compatible chat endpoint with JSON-schema / JSON mode.
- `extractor.py`: send only usable segments (confidence ≥ threshold or doctor-fixed), validate against Pydantic schema, retry once on failure.
- Care card generation: LLM writes the local-language wording; **code** fills medicine names, numbers and schedule from SOAP JSON.
- `sourcing.py`: verify every cited segment exists and supports the item (normalised substring/fuzzy match on drug name or value). Failures produce `unsourced` flags.
- Endpoint `POST /api/consultations/{id}/generate`.

**AC**
- With mock providers, each demo script produces SOAP JSON and a care card matching the schema.
- Unclear (amber, unfixed) segments are not sent to the LLM.
- A test that injects a fake medicine with no source produces an `unsourced` flag.
- Missing fields appear in `missing_fields` and render as "Not stated".

### Phase 4 — Safety engine

- Implement every check in 6.6 as a pure function, plus `engine.py` that runs all and upserts `safety_flag` rows (keeping already-resolved flags resolved if the underlying item is unchanged).
- Re-run safety after every note or care card edit.
- Endpoints: `POST /api/flags/{id}/resolve`, `POST /api/consultations/{id}/approve` (409 while any `block` flag is open).

**AC** (`test_safety.py`)
- Ramesh + Augmentin → `allergy` block flag.
- Lakshmi (on Crocin) + Dolo 650 → `duplicate_salt` block flag.
- Ananya (20 kg) + Dolo 650 one tablet → `paediatric_dose` block flag (650 mg = 32.5 mg/kg > 15).
- Ananya + Calpol 250 suspension 5 ml → no dose flag (12.5 mg/kg).
- Unmatched drug name → `unclear_drug` flag.
- Care card days ≠ SOAP days → `care_card_mismatch` flag.
- Approve returns 409 with open block flags and 200 after all are resolved.

### Phase 5 — Review screen and source highlighting

- Build the three-panel Review page (6.11): transcript, editable SOAP (structured fields + medicine table), phone-sized care card preview.
- Source highlighting: click an item → scroll to and highlight its source segments; hover shows a tooltip with the quoted sentence.
- Safety panel with grouped flags, severity colours, click-to-jump, Resolve / Acknowledge with optional note.
- Approve bar: disabled with a count of open flags ("3 issues to resolve").
- Every edit calls PATCH and writes `audit_log`.
- `UnclearPrompt` for unclear drugs and amber segments: Confirm / Edit / Re-record (Re-record falls back to Edit in demo mode).
- Correction confirmation UI: both values shown, later one preselected.

**AC**
- Full demo run: generate → see flags → click Augmentin → transcript sentence highlights → remove or change it → allergy flag clears → resolve the rest → Approve enables.
- Every edit appears in `audit_log` with before/after values.
- Layout works at 1366×768 and 1920×1080 without horizontal scrolling.

### Phase 6 — Approval and PDF export

- After approval, lock editing (read-only badge "Approved by Dr. Demo at hh:mm").
- `PrintView.tsx` + `print.css`: EMR print layout (patient header, SOAP, medicine table, "ICD-10 suggested", doctor signature line) and care card print layout (large text, local script, morning/afternoon/night icons ☀️ 🌤️ 🌙, food cue icons, red flags in a bordered box).
- Export buttons call `window.print()` with the right view.

- WhatsApp share:
  - Backend `GET /api/care-cards/{id}/whatsapp-text` builds the message from care card JSON in a fixed order: greeting → medicine schedule (one line per medicine, brand in Latin script in brackets, ☀️/🌤️/🌙 and food cue) → water/rest/diet → red flags (⚠️) → follow-up → "Approved by Dr. Demo".
  - Keep the message under 1,500 characters so the encoded link stays reliable; if longer, shorten the diet/advice lines first, never the medicines or red flags.
  - Frontend `lib/whatsapp.ts`: `buildWhatsAppUrl(phone, text)` strips non-digits from the phone and returns `https://wa.me/<digits>?text=<encodeURIComponent(text)>`.
  - The share dialog shows the number (editable) and the full message preview before opening the link.
  - Log the share in `audit_log` (action `whatsapp_share_opened`).

**AC**
- Approved consultation produces two clean printable pages; Hindi and Kannada text render correctly in the browser's "Save as PDF".
- Export and WhatsApp buttons are hidden before approval; the WhatsApp endpoint returns 409 before approval.
- Clicking "Send on WhatsApp" opens WhatsApp Web/desktop with the Hindi or Kannada message prefilled and readable.
- `vitest`: `buildWhatsAppUrl("+91 90000 00001", "नमस्ते")` returns `https://wa.me/919000000001?text=%E0%A4%A8...`.

### Phase 7 — Live microphone and real STT

- `recorder.ts`: MediaRecorder, 5-second chunks (`audio/webm;codecs=opus`), uploaded to `POST /api/consultations/{id}/audio` with `seq`.
- Real waveform from Web Audio `AnalyserNode`.
- Implement `stt_sarvam.py` and `stt_deepgram.py` behind `STTProvider` (keep `stt_mock.py` as default). Pass the drug dictionary brands as vocabulary/keyword hints where the provider supports it.
- Results go through the same cleanup/corrections/matcher pipeline and WebSocket as demo mode.
- Mic denied → instructions + dictation pane (6.12) using `POST /transcript/paste` (split by line; "Doctor:"/"Patient:"/"D:"/"P:" set speaker).

**AC**
- With a real provider key, speaking a short Hinglish consultation produces live segments.
- Without keys, live mode shows a clear "No speech provider configured — use demo mode or paste transcript" message.
- Dictating into the dictation pane with Wispr Flow (or typing) produces segments and the rest of the flow works.

### Phase 8 — Care card audio (TTS)

**Sarvam TTS provider (`providers/tts_sarvam.py`, Member C)**
- Call `POST https://api.sarvam.ai/text-to-speech` with header `api-subscription-key: $SARVAM_API_KEY` and JSON body:
  `{"text": "...", "language_code": "hi-IN" | "kn-IN" | "en-IN", "model": $SARVAM_TTS_MODEL, "speaker": $SARVAM_TTS_SPEAKER (omit if blank), "pace": $SARVAM_TTS_PACE, "output_audio_codec": "mp3"}`.
- The response is JSON with an `audios` array of **base64** strings; decode and concatenate them.
- Each request accepts at most **2,500 characters**. Split the script at sentence boundaries (`।`, `.`, `?`, `!`) into chunks ≤ 2,000 characters, synthesise in order, and join the audio.
- Map our language codes: `hi → hi-IN`, `kn → kn-IN`, `en → en-IN`. `supports()` returns true for these three when a key is set.
- On 429 or 5xx: retry once after 1 second, then raise so the frontend falls back to browser TTS. On 400 (e.g. invalid speaker), log the response — it lists valid speakers.
- Check the current request fields against Sarvam's docs before building, since models and speaker names change.

**Backend (Member B)**
- `GET /api/care-cards/{id}/audio`: build the TTS script, call the provider, save to `backend/data/audio/<care_card_id>_<version>.mp3`, store the path in `care_card.audio_path`, return `audio/mpeg`.
- **Cache:** reuse the saved file while the care card is unchanged; any care card edit bumps the version so the next request regenerates the audio. Pre-generate in the background right after approval so playback starts instantly in the demo.
- TTS script built from care card JSON in a fixed order: greeting → each medicine with timing and food cue → hydration/rest/diet → red flags → follow-up. Write numbers as the card shows them; say brand names once in Latin form ("Dolo 650") so they're pronounced as the pharmacist expects.

**Frontend (Member A)**
- Play audio button streams `/api/care-cards/{id}/audio` into an `<audio>` element with play/pause and a progress bar.
- If the request fails, fall back to browser `speechSynthesis` with a `hi-IN` / `kn-IN` / `en-IN` voice; if none exists, hide the button.
- "play card" voice command triggers the same button.

**AC**
- With `SARVAM_API_KEY` set, Play audio reads the Hindi and the Kannada demo cards aloud in natural Sarvam voices.
- Second playback of an unchanged card is served from cache (no new Sarvam call — check logs).
- Editing the card and pressing Play produces new audio matching the edit.
- A card longer than 2,500 characters plays completely (chunking works).
- With no key, or the API forced to fail, the browser voice plays instead, or the button is hidden — no error dialog.

### Phase 9 — Voice commands (required — voice must be the primary input)

- "Hold to command" push-to-talk button (and spacebar) on the Patient Picker and Review screens; disabled on the Consultation screen while recording.
- Every main button shows its voice command as a hint.
- Capture speech (STT provider or browser Web Speech API), parse with `voice/commands.ts`, show the parsed action as a confirmation chip ("Change Dolo 650 timing → after food? ✓ / ✕") before applying.
- Doctor-added medicines get the "Doctor added" badge and `source: "doctor_command"`.

**AC**
- All commands in Section 7 work with typed input in a dev text box (for testing) and with voice when available.
- "approve" only opens the confirmation; it never approves directly.
- Commands are ignored while recording.
- The full demo (Section 10) can be completed by voice for every step except consent and End Consultation.

### Phase 10 — Robustness

- `offlineQueue.ts`: if upload fails or `navigator.onLine` is false, store chunks in IndexedDB with `seq`, show "Offline – recording saved", retry in order on `online` event.
- Language uncertain → `LanguagePicker` required before generate.
- Global error boundary; friendly toasts for API failures.
- `test_api_flow.py`: full flow for each demo script via the API (create → consent → replay → end → generate → resolve flags → approve).

**AC**
- Turning the network off in DevTools mid-recording, then on again, loses no chunks.
- All backend tests pass.

### Phase 11 — Polish and demo prep

- Clean clinic look: white/teal palette, clear typography, consistent spacing, loading skeletons for generation.
- Spoken confirmation after generation: "Your consultation notes and patient instructions are ready for review." (Sarvam TTS in English, pre-generated once at startup and cached; can be muted).
- Keyboard shortcut `D` on the PatientPicker to start the main demo script instantly.
- README "3-minute demo" section matching Section 10.
- Remove console errors and warnings.

**AC**
- A fresh clone runs with `make dev` and no API keys, and the full demo works start to finish in under 3 minutes.

---

## 10. Demo script (target ~3 minutes)

1. Pick Ramesh Kumar (penicillin allergy) → consent → start (demo mode or live).
2. Patient speaks Hinglish ("mujhe teen din se fever hai…"); doctor interjects in English; one self-correction ("twice… no, thrice daily"); one amber unclear segment.
3. End consultation → choose Hindi → Generate Notes.
4. SOAP note and Hindi care card appear side by side; safety panel shows the Augmentin allergy flag.
5. Click Augmentin → its source sentence highlights in the transcript.
6. Hold to command: "remove Augmentin" → flag clears; "confirm thrice daily"; "next issue" → fix the amber segment by voice.
7. "Approve" → confirm → "play card" → "send on WhatsApp" → "export PDF".
8. (Optional, ~20 seconds) Show Wispr Flow dictating into the dictation pane, and a clip of the team prompting the coding agent by voice (Section 15).

Keep demo mode one click away in case the live mic fails.

## 11. Success metrics (from Impact submission)

- Documentation time per consultation: 10–15% reduction vs a one-week baseline
- Medication name/strength/dose extraction: ≥ 95% field-level accuracy before corrections
- Patient teach-back: ≥ 80% correctly explain their medication schedule
- SOAP completeness: ≥ 95%, unstated info marked "Not stated"
- Zero clinically significant medication discrepancies in audited, approved cards

## 12. Out of scope (for now)

- WhatsApp Business API, automated sending or sending PDF attachments (click-to-chat link only)
- Authentication, multi-doctor accounts, real EMR/HIS integration
- Real patient data
- Mobile layout beyond basic responsiveness

## 13. Open questions — resolve before Phase 7

- [x] ~~Wispr Flow access~~ — **Resolved:** the app may use any speech engine, but voice must be the primary input. Wispr Flow is used to *build* the project (Section 15) and can dictate into the dictation pane (6.12).
- [ ] Which speech provider handles Kannada-English code-mixing best? Test with a 30-second sample.
- [x] ~~TTS provider~~ — **Decided: Sarvam (Bulbul).** Still to do: listen to a few Hindi and Kannada speakers with a sample care card and set `SARVAM_TTS_SPEAKER`.
- [ ] Which LLM will be used for extraction (needs reliable JSON output)?
- [ ] Team ownership: frontend, backend/pipeline, speech/TTS, demo/pitch.

---

## 14. Team split and integration

Three members work in parallel. Each owns a separate set of folders, so nobody edits the same file at the same time. The only shared files are the **contracts** (14.2), which are agreed together on day one and then frozen.

### 14.1 Who owns what

| | **Member A — Frontend** | **Member B — Backend core** | **Member C — AI & voice** |
|---|---|---|---|
| Owns | everything in `frontend/` except `src/voice/` | `backend/app/main.py`, `config.py`, `db.py`, `models.py`, `seed.py`, `audit.py`, `routers/`, `safety/`, `pipeline/sourcing.py`, `pipeline/drug_matcher.py`, `data/drugs.json`, `tests/test_safety.py`, `tests/test_sourcing.py`, `tests/test_drug_matcher.py`, `tests/test_api_flow.py`, CI | `backend/app/providers/`, `pipeline/cleanup.py`, `pipeline/corrections.py`, `pipeline/extractor.py`, `pipeline/prompts/`, `data/demo_scripts/`, `frontend/src/voice/`, `tests/test_cleanup.py`, `tests/test_corrections.py`, LLM mock fixtures |
| Builds | Patient picker, consultation screen, live transcript, waveform, recorder + offline queue, review screen, source highlighting UI, safety panel, approve bar, print views, WhatsApp share dialog + `lib/whatsapp.ts`, browser TTS playback | Database, all REST + WebSocket endpoints, demo replay over WebSocket, safety engine, source verification, approval lock, audit log, WhatsApp message text endpoint, PDF data endpoints | Speech-to-text providers, LLM providers + prompts, extraction + care card generation, filler removal, self-correction detection, TTS provider, demo scripts, voice-command parser |
| Phases (Section 9) | 0 (frontend), 5, 6 (UI), 8 (playback), 10 (offline), 11 (UI polish) | 0 (backend), 1, 2 (endpoints + WS), 4, 6 (backend), 10 (API tests) | 2 (cleanup, corrections, scripts), 3, 7 (providers), 8 (provider), 9 (parser) |

Member C also owns the speech-provider research in Section 13, since it decides which providers get built.

### 14.2 Contracts — agree on day one, then freeze

Do this together in one sitting (about 2–3 hours) before anyone builds features. This is what makes the pieces fit later.

1. **`backend/app/schemas.py`** — every Pydantic model: `Patient`, `Segment`, `Tag`, `SoapNote` (shape in 6.4), `CareCard`, `SafetyFlag`, `ReviewResponse`, `GenerateRequest`, WebSocket message. Member B writes it; A and C review.
2. **Endpoint list** — Section 6.5 exactly. Member B creates every route on day one returning fixture data (stubs), so the frontend can call real URLs immediately.
3. **`shared/fixtures/*.json`** — realistic sample responses for the Hinglish penicillin script: patient list, transcript segments, extraction output, full review response with flags. Member C writes the extraction fixture, Member B the rest. A test checks every fixture validates against `schemas.py`.
4. **Python function signatures between B and C** — B calls only these; C implements them:

```python
# pipeline/cleanup.py
def clean_text(raw: str, language: str) -> str: ...

# pipeline/corrections.py
def detect_corrections(text: str) -> list[Correction]: ...

# pipeline/extractor.py
async def generate_soap(segments: list[Segment], patient: Patient) -> SoapNote: ...
async def generate_care_card(note: SoapNote, patient: Patient, language: str) -> CareCard: ...

# providers/base.py  (protocols in 6.2)
def get_stt() -> STTProvider: ...
def get_llm() -> LLMProvider: ...
def get_tts() -> TTSProvider: ...
```

   On day one C commits stub versions that return fixture data, so B's endpoints work end to end before the real AI exists.
5. **WebSocket message format:**

```json
{"type": "segment", "segment": { "...": "Segment" }, "tags": [{"kind": "medicine", "value": "Dolo 650", "segment_id": 5}]}
{"type": "status", "status": "recording" }
{"type": "error", "message": "..." }
```

6. **Frontend types are generated, not hand-written.** Member A runs `npm run gen:types` (uses `openapi-typescript` against `http://localhost:8000/openapi.json`) to produce `src/types.ts`. When the backend schema changes, regenerate — never edit by hand.

**Changing a contract after day one:** open a PR labelled `contract-change`, update the schema, fixtures and stubs in the same PR, and get approval from both other members before merging.

### 14.3 Working without waiting on each other

| Member | Works against | Switch to real |
|---|---|---|
| A | `VITE_USE_FIXTURES=true` serves `shared/fixtures` from `api/fixtures.ts`; demo transcript replay simulated client-side from the segments fixture | Set `VITE_USE_FIXTURES=false` once B's endpoints are live (day 2) |
| B | C's stub functions returning fixtures | C replaces stub bodies; signatures don't change |
| C | Runs own functions directly from pytest and a small CLI: `python -m app.pipeline.extractor data/demo_scripts/hinglish_fever_penicillin.json` | B's `/generate` endpoint calls the same functions automatically |

### 14.4 Git workflow

- `main` is protected: merge only through pull requests, and CI must pass.
- Branch names: `a/<feature>`, `b/<feature>`, `c/<feature>` (e.g. `a/review-screen`, `c/sarvam-stt`).
- Small PRs (under ~400 changed lines), at least one review from another member.
- Pull `main` every morning and before opening a PR.
- CI (`.github/workflows/ci.yml`) runs on every PR: backend `pytest`, frontend `vitest` + `tsc --noEmit`, fixture-vs-schema validation, and a check that `types.ts` matches the current OpenAPI output.
- `.env` is never committed; keys are shared privately. `.env.example` lists every variable.

### 14.5 Integration checkpoints

Merge to `main` and run the whole app together at each checkpoint. Fix integration bugs before starting new work.

| Checkpoint | What must work end to end | Needs |
|---|---|---|
| **C1 — Skeleton** (end of day 1) | Contracts frozen; frontend loads patients from the real backend; stubs return fixtures for every endpoint | A0, B0, B1, C stubs |
| **C2 — Demo flow** | Pick patient → consent → demo transcript streams over WebSocket with fillers removed and corrections tagged → End | A (consultation screen), B2, C2 |
| **C3 — Generate + safety** | Generate Notes with mock LLM → review screen shows SOAP, care card, flags, source highlighting → resolve flags → Approve | A5, B4, C3 |
| **C4 — Share + voice** | Approve → PDF export, WhatsApp share dialog with Hindi/Kannada message, Play audio; voice commands drive the review screen | A6, A8, B6, C8, C9 |
| **C5 — Live mic** | Live mic with real STT, dictation pane, offline queue | A7, A10, B10, C7 |
| **C6 — Demo-ready** | Fresh clone runs with no keys; 3-minute demo rehearsed twice without errors | Everyone |

C3 is the most important milestone: at that point you have a complete, demo-able product even if live speech never works.

### 14.6 Suggested schedule

| Day | Member A | Member B | Member C |
|---|---|---|---|
| 1 | **Together:** contracts (14.2), repo setup, CI. Then frontend scaffold + fixtures mode | **Together.** Then models, seed, stub endpoints, drug matcher | **Together.** Then stubs, demo scripts, cleanup + corrections |
| 2 | Patient picker, consultation screen, live transcript | WebSocket demo replay, segment PATCH, consent/end | Prompts, mock LLM fixtures, extractor + validation |
| 3 | Review screen, SOAP editor, care card preview | Safety engine + tests, sourcing, approve lock | Care card generation, real LLM provider, speech-provider test |
| 4 | Source highlighting, safety panel, unclear/correction prompts | Audit log, edit endpoints re-running safety, **C3 checkpoint** | STT provider (Sarvam/Deepgram), drug-name hints |
| 5 | Print views, WhatsApp dialog, TTS playback, push-to-talk + command hints | WhatsApp text endpoint, API flow tests | Voice-command parser, TTS provider |
| 6 | Recorder, real waveform, offline queue, polish | Bug fixes, performance, README | Live-mic tuning with real code-mixed speech |
| 7 | **Together:** C6 — rehearse the demo, fix bugs, record a backup demo video | | |

Adjust the days to your actual deadline; keep the checkpoint order.

### 14.7 Prompt for each member's coding agent

Each member starts their opencode session with:

> Read `plan.md` fully. I am **Member [A/B/C]** (Section 14.1). Only create or edit files I own. Do not change contract files (Section 14.2) unless I explicitly ask. Work on **Phase [N]** tasks for my role only. When done, run the tests, list each acceptance criterion with pass/fail, and stop.


---

## 15. Building with Wispr Flow (required by the hackathon)

The theme is "build by talking, not typing": Round 1 answers, specs and prompts to coding tools should be dictated with Wispr Flow.

**Setup (each member, day 1)**
- Install the Wispr Flow desktop app and use it for prompts to opencode, PR descriptions, commit messages and submission answers.
- Add project words to Wispr Flow's dictionary so they come out spelled correctly: SOAP, EMR, ICD-10, Dolo 650, Augmentin, Pan-D, Telma, Crocin, Azithral, Calpol, FastAPI, SQLModel, Zustand, Vite, WebSocket, Sarvam, Deepgram, opencode, Hinglish, Kanglish.

**Evidence for the submission**
- Keep `docs/voice-build-log.md` (anyone may append; add new entries at the bottom to avoid merge conflicts): date, member, what was dictated (e.g. "Phase 4 prompt to opencode").
- Each member records 2–3 short screen clips of dictating a prompt to opencode and the result. Keep them in a shared drive folder, not the repo.
- Use one clip in the final demo video (Section 10, step 8).

**Dictating prompts to the coding agent**
- Start with the role line from 14.7, then the phase and one task: "I'm Member B. Phase 4. Build the duplicate-salt check and its tests. Stop when the tests pass."
- Say file and function names slowly, and check how Wispr Flow wrote the code words before sending.
- For long instructions, dictate into a scratch note first, check it, then paste it in.
