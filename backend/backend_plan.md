# Member B — Backend Core: Phase-by-Phase Plan

Source of truth: `plan .md` (Section 9 phases, Section 14 ownership/contracts). This plan covers only files owned by Member B (14.1). Shared contracts (14.2) are frozen after day one; changes require a `contract-change` PR approved by A and C.

## Day 0 — Contracts before any feature work (with A and C)

- Write `backend/app/schemas.py`: every Pydantic model — `Patient`, `Segment`, `Tag`, `SoapNote` (exact 6.4 shape), `CareCard`, `SafetyFlag`, `ReviewResponse`, `GenerateRequest`, WS messages. A and C review; after this it's frozen.
- Create every route in 6.5 as a **stub returning fixture data**, so A can call real URLs immediately.
- Write your fixtures: `shared/fixtures/patients.json`, `segments_hinglish_fever_penicillin.json`, `review_hinglish_fever_penicillin.json`. C writes the extraction fixture.
- Agree and freeze the cross-member signatures: `clean_text`, `detect_corrections`, `generate_soap`, `generate_care_card`, `get_stt/get_llm/get_tts`, and the WS message format.
- **AC:** all stub endpoints return fixture-shaped data; A can generate `frontend/src/types.ts` from `/openapi.json`; fixture-vs-schema validation passes.

## Phase 0 — Backend scaffolding

- `backend/app/main.py`: FastAPI app, CORS for `http://localhost:5173`, router registration, `GET /api/health` → `{"status":"ok"}`.
- `backend/config.py` (env vars/provider selection), `backend/db.py` (engine, session, `create_all` on startup), `backend/requirements.txt`, `.env.example`, CI workflow, README run commands. Coordinate root `dev` script with A.
- **AC:** health check passes; `pytest` runs; CORS works from the Vite origin.

## Phase 1 — Data layer, seed, drug matcher

- `models.py`: all seven tables from 6.3. `seed.py`: four synthetic patients from 6.9 (fictional `+91 90000 0000X` phones).
- `data/drugs.json` (demo values, 6.8) + in-memory index loader; `pipeline/drug_matcher.py`: normalise → alias → fuzzy (`rapidfuzz`, ratio ≥ 85), number-word handling.
- `GET /api/patients`, `GET /api/patients/{id}`.
- **AC:** patient cards render (A's side) with allergies/active meds; `test_drug_matcher.py`: “dolo six fifty” → Dolo 650, “augmenten” → Augmentin 625, “pan dee” → Pan-D, unknown → no match.

## Phase 2 — Consultation flow + demo WebSocket replay

- Endpoints: `POST /api/consultations`, `/consent`, `/end`, `GET /api/demo/scripts`.
- WS `/ws/consultations/{id}/transcript`: replay C's demo scripts with `delay_ms`; run each segment through C's `clean_text`, `detect_corrections` and your matcher; persist `transcript_segment` (raw + clean text, `corrections`, `flagged` for confidence < 0.75); push `{type: "segment", segment, tags}` and status/error messages.
- One-tap relabel/text edit via `PATCH /api/segments/{id}` (sets `doctor_fixed`). Consent must gate recording.
- **AC:** full scripted consultation streams with timing; fillers removed from display but raw stored; correction tagged with both values; low-confidence segment amber; recording blocked before consent.

## Phase 3 — Extraction pipeline wiring + sourcing

- `POST /api/consultations/{id}/generate`: filter usable segments (confidence ≥ `CONFIDENCE_THRESHOLD` or `doctor_fixed`), call C's `generate_soap`/`generate_care_card`, persist `note` and `care_card`, return flags. (C's extractor does the actual LLM call/validation/retry.)
- `pipeline/sourcing.py`: verify every cited segment exists and supports the item (normalised substring/fuzzy on drug name/value); emit `unsourced` flags. Skeleton `safety/engine.py` here so generate can return flags; fill checks in Phase 4.
- **AC:** each demo script produces schema-valid SOAP + care card offline; amber unfixed segments excluded; injected fake medicine with no source → `unsourced` flag; missing fields in `missing_fields`.

## Phase 4 — Safety engine, edits, approval lock

- Pure checks in `safety/`: allergy, duplicate_salt, paediatric_dose, unclear_drug, unsourced, low_confidence, correction, care_card_mismatch, missing_core. `engine.py` upserts `safety_flag` rows while preserving resolutions for unchanged items.
- `PATCH /api/notes/{id}`, `PATCH /api/care-cards/{id}` (re-run safety, bump care card version for audio cache); `POST /api/flags/{id}/resolve`; `POST /api/consultations/{id}/approve` → 409 while open `block` flags. `audit.py` for all edits.
- **AC:** all seven `test_safety.py` scenarios from 6.6 pass (Ramesh/Augmentin allergy, Lakshmi/Dolo duplicate salt, Ananya 32.5 mg/kg block vs Calpol 12.5 mg/kg clean, unmatched drug, card mismatch, approve 409 → 200).

## Phase 5 — Review endpoint support (A builds UI)

- `GET /api/consultations/{id}/review`: note + care card + flags + segments, with `related_item_id` and `source_segment_ids` so A can highlight and jump. Every edit writes before/after `audit_log`.
- **AC:** full demo run works: generate → click Augmentin → source sentence highlighted → edit → flag clears → resolve → approve; A's layout at 1366×768 and 1920×1080.

## Phase 6 — Approval + WhatsApp backend

- `GET /api/care-cards/{id}/whatsapp-text`: 409 unless approved; fixed order greeting → medicines (Latin brand + ☀️/🌤️/🌙 + food cue) → water/rest/diet → red flags (⚠️) → follow-up → “Approved by Dr. Demo”; trim diet/advice first to stay under 1,500 chars. Log `whatsapp_share_opened`.
- **AC:** endpoint 409 before approval; A's `buildWhatsAppUrl` test passes; Hindi/Kannada message prefilled and readable.

## Phase 7 — Live mic backend support

- `POST /api/consultations/{id}/audio`: multipart chunk + `seq`, call C's `get_stt()`, persist segments through the same cleanup/corrections/matcher pipeline and WS push.
- `POST /api/consultations/{id}/transcript/paste`: split lines, `Doctor:`/`Patient:`/`D:`/`P:` set speaker, otherwise `unknown`.
- **AC:** no-key mode shows A's clear fallback message; Wispr Flow/typed dictation produces usable segments.

## Phase 8 — Care card audio backend

- `GET /api/care-cards/{id}/audio`: build script in fixed order, call C's `get_tts()`, save `backend/data/audio/<id>_<version>.mp3`, store `audio_path`, return `audio/mpeg`; cache while unchanged, bump version on edit, pre-generate in background after approval; 404 for unsupported language.
- **AC:** Sarvam Hindi/Kannada playback works; second play is cache hit; edited card regenerates; >2,500-char card plays fully via C's chunking; failure falls back to browser TTS (A).

## Phase 9 — Voice command backend support (A/C build UI/parser)

- Ensure `PATCH /api/notes/{id}` handles `source: "doctor_command"` for added medicines (unsourced flag acknowledged as doctor-added) and removal/addition is audited.
- **AC:** demo commands (`remove Augmentin`, `add Azithral 500`, `change Dolo to after food`) apply through the API with audit entries; approve never happens directly from a command.

## Phase 10 — Robustness

- `test_api_flow.py`: full create → consent → replay → end → generate → resolve → approve for each demo script. Harden error mapping (409/404/validation), language-uncertain gating on generate.
- **AC:** all backend tests pass; offline chunk replay preserving `seq` order works with A's IndexedDB queue.

## Phase 11 — Demo prep

- Startup pre-generated spoken confirmation cache (if implemented backend-side), README run steps, CI green, console clean.
- **AC:** fresh clone runs `make dev` with no keys; full demo under 3 minutes.

## Practical notes

- Branch as `b/<feature>`; small PRs (<400 lines), one review from A or C.
- Hard dependency on C: demo scripts, `clean_text`, `detect_corrections`, `generate_soap`, `generate_care_card`, providers. Build against their stub versions at C1, then swap bodies without changing signatures.
- Biggest risk: schema changes after freeze. Keep `source`/`corrected`/`version` fields present from day one so Phase 9 and Phase 8 don't need contract changes.
