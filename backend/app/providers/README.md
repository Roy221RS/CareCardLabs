# Providers (Member C)

Factories live in `base.py`; Member B reaches them through
`app/provider_bridge.py`. No key is needed to run the app offline.

| Env | Default | Behaviour |
|---|---|---|
| `LLM_PROVIDER=mock` | yes | Deterministic extraction for the three demo scripts; no network. |
| `LLM_PROVIDER=openai_compat` | | Needs `LLM_BASE_URL`, `LLM_API_KEY`, optional `LLM_MODEL`. Uses `/chat/completions` with JSON mode. |
| `TTS_PROVIDER=sarvam` | when key present | Sarvam Bulbul via `POST /text-to-speech`; base64 `audios` decoded, 2,000-char sentence chunks, one retry on 429/5xx. |
| `TTS_PROVIDER=browser` | no key | `supports()` is false; Member A uses `window.speechSynthesis`. |
| `TTS_PROVIDER=mock` | | Offline marker returning `ID3-MOCK-AUDIO` for tests. |
| `STT_PROVIDER=sarvam` | when key present | Sarvam Saaras v4 REST for live chunks; batch diarization after End Consultation. |
| `STT_PROVIDER=mock` | no key | Offline stub returning zero segments; demo replay/paste supplies transcript. |
| `SARVAM_STT_MODE` | `codemix` | `codemix`, `transcribe`, `verbatim`, `translit`, `translate`. Codemix is best for Hinglish/Kanglish. |
| `SARVAM_STT_MODEL` | `saaras:v4` | STT model for both REST and batch jobs. |
| `SARVAM_DIARIZE_ON_END` | unset | Set to `1` to opt in to batch diarization on every End; otherwise pass `?diarize=true`. |
| `SARVAM_KEYTERMS_FILE` | `data/drugs.json` | Optional override for drug-brand keyterms (max 50). |

## Sarvam STT CLI smoke test

No frontend needed. Put a bilingual doctor/patient clip anywhere and run:

```powershell
cd backend
.venv\Scripts\python -m app.providers.stt_cli --audio "$env:USERPROFILE\Downloads\consultation.wav" --dry-run
.venv\Scripts\python -m app.providers.stt_cli --audio "$env:USERPROFILE\Downloads\consultation.wav" --doctor-speaker auto --out stt-result.json
.venv\Scripts\python -m app.providers.stt_cli --audio "$env:USERPROFILE\Downloads\short.wav" --rest
```

- Default mode is the **Batch API with diarization** (spends credits). It prints
  `speaker: doctor|patient`, text, timings and detected language.
- `--doctor-speaker 0|1` fixes the mapping; `auto` treats the first voice as the
  doctor unless that voice greets the doctor ("hello doctor", "namaste doctor",
  "ಡಾಕ್ಟರ್ ..."), which means the patient spoke first.
- `--rest` makes one ≤30-second REST request and returns `unknown` speakers —
  useful for a cheap mic/format check before paying for diarization.
- `--dry-run` prints the request settings only. `--out` writes the same JSON to
  a file. The API key is never printed.
- `--from-json saved.json` re-applies the speaker rule offline — no Sarvam call
  and no credits. This fixes a single-voice "hello doctor" clip that was
  previously labelled `doctor`; with no second voice it now maps to `patient`
  and reports `doctor_speaker_resolved: "none"`.
- Exit codes: `0` success, `2` bad input, `3` provider failure.

### Live server integration

`POST /api/consultations/{id}/audio` now stores each raw chunk in the gitignored
`backend/data/audio/{id}/` directory and transcribes it through
`get_stt()` → `SarvamSTT`. After the doctor presses End:

```powershell
Invoke-RestMethod -Method Post "http://localhost:8000/api/consultations/$id/end?diarize=true&doctor_speaker=0"
```

This runs the batch diarization helper and relabels matching segments in the
review JSON. Doctor-edited (`doctor_fixed`) segments are never overwritten.
Single WAV chunks are merged correctly; multiple compressed WebM chunks cannot
be merged safely, so use the CLI with one full clip for that demo path.

## TTS CLI smoke test

No frontend and no new dependencies:

```powershell
cd backend
.venv\Scripts\python -m app.providers.tts_cli --dry-run --language hi
.venv\Scripts\python -m app.providers.tts_cli --mock --language en --text "hello"
.venv\Scripts\python -m app.providers.tts_cli --language hi --out tts-test.mp3
```

`--dry-run` and `--mock` never call Sarvam. Live mode reads the repo-root
`.env` directly (Docker is not required), writes the MP3 to `--out` and prints
a redacted JSON summary. `--demo <script-id>` uses a short preset for one of
the three demo scripts. Exit codes: `0` success, `2` unsupported/empty input,
`3` provider or write failure.

## Speech-to-text behaviour

`get_stt()` returns `MockSTT` for `STT_PROVIDER=mock` (zero segments, never
invented clinical speech) and `SarvamSTT` for `STT_PROVIDER=sarvam`. Deepgram is
still deferred and raises the documented 503 message. `stt_sarvam.py` uses
`saaras:v4` in `codemix` mode with drug-brand keyterms, which is the right fit
for Hindi/Kannada + English consultation speech.

Speaker diarization is only available on Sarvam's Batch API, so live chunks are
initially labelled `unknown`; the opt-in end-of-consultation batch pass maps
speaker IDs to `doctor`/`patient`. Sarvam identifies distinct voices, not
clinical roles — hence the explicit `--doctor-speaker`/`?doctor_speaker=` flag.
Literal overlapping speech may still be imperfect; separate doctor/patient
tracks in Member A's recorder remain the most robust option.

## Extraction safety

- Only usable segments (confidence ≥ threshold or `doctor_fixed`) reach the LLM.
- The care-card prompt writes wording only; `extractor.py` fills medicine names,
  numbers and the ☀️/🌤️/🌙 schedule from the SOAP note.
- Invalid JSON is retried once with the validation error appended, then fails
  with "Could not generate notes — retry" — never partial clinical output.
