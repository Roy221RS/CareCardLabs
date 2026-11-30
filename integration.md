# Frontend ↔ Backend Integration Plan

This file tracks the work needed to align the current frontend with the backend contract described in `frontend/BACKEND_INTEGRATION.md`.

Source of truth:
- `backend/app/schemas.py`
- FastAPI OpenAPI: `http://localhost:8000/openapi.json`
- `frontend/src/voice/README.md`

Ground rules:
- Synthetic patients only; no invented clinical data and no LLM safety decisions.
- Consent, End Consultation, voice-command confirmation, and approval stay deliberate and visible.
- `frontend/src/types.ts` is generated from OpenAPI and must not be hand-edited.
- Keep `/api` and `/ws` relative so both Vite `5173` and Docker `3000` work without CORS changes.
- No git actions: no add, commit, push, or repo operations.

## Current mismatches found

1. `frontend/src/types.ts` is stale versus the live backend OpenAPI schema.
2. `src/voice/commands.ts` exports `VoiceCommand` / `parseVoiceCommand` / `describeCommand`, but the handoff and README specify `VoiceAction` / `parseCommand` / `describeAction` / `VOICE_HINTS`.
3. The parser does not yet enforce “return `null` while recording”.
4. `api.drugMatch` uses `?name=...`; backend expects `?query=...`.
5. `api.manualEntry()` is missing.
6. Backend `plan.advice` is now `AdviceItem[]`, but the UI renders advice as plain strings.
7. Review worklist must use structured `review.missing_fields`, not `note.missing_fields` strings.
8. Visible voice placeholders still contain hardcoded names such as “Ramesh”.
9. The handoff says connect the WebSocket before consent, but the backend rejects non-recording consultations. Keep the current after-consent connection.
10. CORS on port `3000` is unnecessary while the frontend uses the nginx/Vite proxies.

## Phase 1 — Types and API contract baseline

- [x] Run `bash scripts/generate-types.sh` to regenerate `frontend/src/types.ts` from live OpenAPI.
- [x] Add aliases in `frontend/src/lib/api-types.ts` for `AdviceItem`, `MissingField`, `ManualEntry`, and `ManualEntryResponse`.
- [x] Change `api.drugMatch` from `?name=...` to `?query=...`.
- [x] Add `api.manualEntry(consultationId, { target, field_path, value })`.
- [x] Add optional `diarize` and `doctor_speaker` params to `api.end`.
- [x] Confirm generated OpenAPI matches the backend schema before moving on.

Status: complete. Backend and generated OpenAPI hashes match (`a0d10c63…`).

Phase 1 build fallout was cleaned up in Phases 2–4. `npm run build` now passes.

## Phase 2 — Voice contract reconciliation

Recommended: align to the documented Member C contract.

- [x] Restore/adapt `frontend/src/voice/commands.ts` to export `parseCommand`, `describeAction`, `VOICE_HINTS`, and `VoiceAction`.
- [x] Enforce `parseCommand(text, { recording: true }) === null`.
- [x] Map `"approve"` to `open_approval`; never call `/approve` directly from a voice command.
- [x] Remove `patientName`; use the patient id selected from the API.
- [x] Carry `source: "doctor_command"` on `add_medicine`.
- [x] Include `utterance` on every action.
- [x] Update `VoiceCommandBar.tsx` to pass recording/disabled context and use `describeAction`.
- [x] Update `Overview.tsx`, `Patients.tsx`, and `Review.tsx` handlers to the new action union.
- [x] Remove hardcoded “Ramesh” / “Augmentin” placeholders from visible UI.
- [x] Resolve spoken medicine names through `/api/drugs/match?query=...` before adding a `doctor_command` medicine.
- [x] Keep the “Doctor added” badge on doctor-command medicines.

Note: `src/voice/` is marked Member C-owned in its README; the documented contract was restored directly, so no compatibility adapter was needed.

## Phase 3 — Review and manual-entry worklist

- [x] Consume structured `review.missing_fields` (`path`, `label`, `kind`, `target`).
- [x] Render an input for each missing field based on its `kind`.
- [x] Save each entry through `/api/consultations/{id}/manual-entry`.
- [x] Merge `ManualEntryResponse` back into review state: note, care card, versions, flags, `care_card_synced`.
- [x] Show “Doctor entered” for `doctor_entered` paths in both note and care card.
- [x] Keep approval as a separate explicit action.
- [x] Ensure manual entries raise informational `doctor_entered` flags, not `unsourced` blockers.

Status: complete. `npm test` passes (34 tests). The backend `doctor_entered` informational-flag behavior is covered by backend pytest; Phase 4 adds the matching UI badges.

## Phase 4 — Provenance and empty-state correctness

- [x] Update `SoapEditor.tsx` to render `AdviceItem` objects (`item.text`, category, source).
- [x] Show source buttons where `source_segment_ids` exist.
- [x] Ensure every medicine, vital, and advice item shows transcript provenance, “Doctor added”, or “Doctor entered”.
- [x] Update `CareCardPreview.tsx` and `PrintView.tsx` to render `Not stated` for empty values.
- [x] Show doctor-entry badges for `doctor_entered` paths.
- [x] Use backend `card.greeting`; never inject patient names into greeting text.
- [x] Do not invent remedies, vitals, diagnoses, allergies, or medicines in the UI.

Status: complete. Voice hint examples now use `<medicine>` / `<value>` placeholders instead of brand names. The capture canvas now renders an equalizer of rounded bars for both live microphone input and demo replay, with a static rest state under reduced motion.

## Phase 5 — Verification

- [x] `cd frontend && npm run gen:types` completes cleanly.
- [x] `cd backend && .venv/bin/python -m pytest -q` passes (155 tests).
- [x] `cd frontend && npm test -- --run` passes (36 tests).
- [x] `cd frontend && npm run build` passes.
- [x] No-key demo flow works end to end:
  create → consent → demo replay → end → generate → review → manual entry → resolve flags → approve → audio / WhatsApp / print.
- [x] No voice command executes during recording.
- [x] `"approve"` only opens confirmation; final approval is separate.
- [x] Approval is blocked while flags are open.
- [x] Patient outputs remain hidden before approval.
- [x] No hardcoded patient names, medicines, vitals, diagnoses, or remedies in UI.
- [x] `http://localhost:3000` and `http://localhost:5173` load with no console errors.
- [x] No horizontal overflow at 1920, 1440, 1366, 1024, 820, 768, and 390 widths.

Status: complete. Notes:
- Backend tests now use an isolated temporary SQLite file via `CARECARD_DB_PATH` and an isolated audio cache via `CARECARD_AUDIO_DIR`, so a developer's demo database or old cached audio cannot make contract tests flaky.
- `STTSegment` lives in `app/providers/models.py`; internal modules import it from there so provider-factory test stand-ins do not break lazy imports.
- The no-key audio endpoint returns `503 TTS unavailable — browser voice can be used`; the review UI falls back to browser speech. WhatsApp text and print actions unlock only after approval.
- Browser verification used headless Chromium with CDP console capture and viewport overflow checks on both dev and Docker URLs.

### Patient records (no seeded demo patient)

- `POST /api/patients` and `PATCH /api/patients/{id}` create and edit doctor-entered records. `name` and `preferred_language` are the only required values; age, weight, sex, phone, allergies and active medicines stay null/empty unless entered.
- `PatientCreate`/`PatientUpdate` are generated into `frontend/src/types.ts`; `frontend/src/types.ts` is never hand-edited.
- `is_synthetic` and `is_demo` are server-owned. Clients cannot mark a record as real or as a legacy demo row.
- Startup no longer seeds a placeholder patient. Rows from earlier demo builds are marked `is_demo` by a SQLite column migration, hidden from `GET /api/patients`, and remain readable by id for existing consultations.
- The Patients screen has Add/Edit forms with chip inputs for allergies and active medicines, an empty state, and search. Starting a consultation uses the selected doctor-entered patient.
- Consent, safety checks, care-card generation, WhatsApp text and audit rows all continue to use the selected patient record; no names or clinical facts are invented.

### Verified provider setup (final)

- Repo-root `.env` is configured for `LLM_PROVIDER=gemini` with `GEMINI_MODEL=gemini-3.5-flash-lite`, blank `GEMINI_BASE_URL`, `TTS_PROVIDER=sarvam`, and `SARVAM_TTS_MODEL=bulbul:v3`; both API keys are supplied locally and the file is gitignored.
- `docker-compose.yml` forwards Gemini variables (`GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_BASE_URL`, `GEMINI_TIMEOUT`) and Sarvam TTS variables (`SARVAM_TTS_MODEL`, `SARVAM_TTS_SPEAKER`, `SARVAM_TTS_PACE`) to the backend.
- End-to-end UI check passed: demo consultation → Gemini note/card generation → review and approval → Sarvam TTS audio playback.
- Final regression: backend pytest 155 passed, frontend tests 36 passed, frontend build passed, `docker compose config --quiet` passed, and headless browser checks found no console errors or horizontal overflow on ports 3000 and 5173.

## Decision resolved

Phase 2 aligned `src/voice/commands.ts` to the documented Member C contract (option 1). No compatibility adapter was needed.
