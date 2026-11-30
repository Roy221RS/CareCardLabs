"""Sarvam Saaras v4 speech-to-text (Member C).

Verified against the current Sarvam docs:

* REST ``POST /speech-to-text`` — short clips (≤30 s), no diarization. This is
  what the live 5-second chunk endpoint uses.
* Batch ``POST /speech-to-text/job/v1`` — full consultation, with
  ``with_diarization=True``. Speaker IDs (``0``/``1``) are mapped to
  doctor/patient by ``parse_diarized_response``.

No new dependencies: only ``httpx`` and the stdlib. No clinical text is ever
invented; empty or failed provider responses produce zero segments.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Literal

import httpx

from app.config import settings
from app.providers.models import STTSegment

logger = logging.getLogger(__name__)

_REST_URL = "https://api.sarvam.ai/speech-to-text"
_JOB_URL = "https://api.sarvam.ai/speech-to-text/job/v1"
_MODES = {"transcribe", "translate", "verbatim", "translit", "codemix"}
_LANGUAGE_CODES = {"hi": "hi-IN", "kn": "kn-IN", "en": "en-IN"}
_EXTENSIONS = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/ogg": "ogg",
    "audio/opus": "opus",
    "audio/webm": "webm",
    "audio/aac": "aac",
    "audio/flac": "flac",
    "audio/x-flac": "flac",
}
_HINDI_SCRIPT = re.compile(r"[\u0900-\u097F]")
_KANNADA_SCRIPT = re.compile(r"[\u0C80-\u0CFF]")
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
_GREETING_TO_DOCTOR = re.compile(
    r"\b(hello|hi|namaste|namasthe|vanakkam|good\s+(morning|evening)|please\s+help\s+me)\b"
    r"[\s,]*\b(doc|doctor)\b"
    r"|\b(doc|doctor)\s*(ji|garu|sir|madam)\b",
    re.IGNORECASE,
)
# A speaker who says "doctor"/"doc" is addressing the doctor, so that voice is
# the patient. This is deliberately broader than a greeting pattern.
_DOCTOR_ADDRESS = re.compile(r"\b(doc|doctor)\b", re.IGNORECASE)
# Conservative cues for the live REST response, which cannot diarize. End-of-
# consultation batch diarization always overrides these labels.
_PATIENT_CUES = re.compile(
    r"\b(mujhe|mere|meri|mera|mujh|kal\s+raat|fever|bukhar|dard|pain|vomit|ulti|"
    r"chakkar|thak|tabiyat|sir\s+mein|please\s+help\s+me|help\s+me|dhanyawad|"
    r"dhanyavaad|thank\s+you\s+(doctor|doc)|tetanus|scrap(ed)?|shin|"
    r"three\s+days\s+ago)\b",
    re.IGNORECASE,
)
_DOCTOR_CUES = re.compile(
    r"\b(after\s+food|khane\s+ke\s+baad|twice\s+daily|thrice\s+daily|once\s+daily|"
    r"\bbd\b|\btid\b|\bod\b|lijiye|le\s+lijiye|take\s+this|tablet\s+se|"
    r"follow\s+up|report|lab\s+test|kya\s+hua|kitne\s+din|kab\s+se)\b",
    re.IGNORECASE,
)
# Doctor-voice instructions. These win over a shared diarization speaker ID so
# a mixed chunk is not flattened into "patient" just because another turn
# addressed the doctor.
_DOCTOR_SPEECH_CUES = re.compile(
    r"\b(prescribe|prescribed|take\s+(the|this|your)?\s*(medicine|medicines|tablet|rest)|"
    r"you\s+can\s+have|you\s+may\s+take|i'll\s+note|i\s+will\s+note|note\s+it\s+down|"
    r"i'll\s+add\s+any\s+other\s+required|i\s+will\s+add\s+any\s+other\s+required|"
    r"no\s+(requirement|need)\s+(of\s+)?any\s+blood\s+tests|follow[- ]?up|"
    r"give\s+you\s+a\s+shot|come\s+lay\s+on\s+the\s+bed|"
    r"what'?s\s+up|what'?s\s+the\s+problem|what\s+is\s+the\s+problem|"
    r"how\s+long\s+was\s+it|where'?s\s+the\s+pain|drink\s+a\s+lot\s+of\s+water|"
    r"drink\s+plenty|don'?t\s+worry|don'?t\s+again|enu\s+paravagilla|"
    r"ella\s+chennagirutte)\b",
    re.IGNORECASE,
)


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


def _headers() -> dict[str, str]:
    key = settings.sarvam_api_key
    if not key:
        raise RuntimeError("SARVAM_API_KEY is required for Sarvam STT")
    return {"api-subscription-key": key}


def normalize_language(hint: str | None) -> str | None:
    """Return a Sarvam BCP-47 hint, or None to auto-detect code-mixed audio."""
    value = (hint or "").strip().lower()
    if value in {"", "auto", "unknown", "mixed", "null", "none"}:
        return None
    value = value.replace("_", "-")
    if value in _LANGUAGE_CODES:
        return _LANGUAGE_CODES[value]
    if value in {"hi-in", "hindi"}:
        return "hi-IN"
    if value in {"kn-in", "kannada"}:
        return "kn-IN"
    if value in {"en-in", "english"}:
        return "en-IN"
    return None  # unknown hints must not become invented language codes


def response_language(code: str | None, text: str) -> Literal["hi", "kn", "en", "mixed"]:
    """Map Sarvam's language_code to our schema, preserving code-mixing."""
    has_hi = bool(_HINDI_SCRIPT.search(text))
    has_kn = bool(_KANNADA_SCRIPT.search(text))
    has_en = bool(_LATIN_WORD.search(text))
    if (has_hi and (has_kn or has_en)) or (has_kn and has_en):
        return "mixed"
    normalized = (code or "").lower()
    # Latin-script Hindi/Kannada is code-mixed too (e.g. "kal raat 101 tha").
    if normalized.startswith("hi") or normalized.startswith("kn"):
        return "mixed" if has_en else ("hi" if normalized.startswith("hi") else "kn")
    if normalized.startswith("en"):
        return "en"
    if has_hi:
        return "hi"
    if has_kn:
        return "kn"
    return "en" if has_en else "mixed"


def load_keyterms(path: str | Path | None = None) -> list[str]:
    """Brand names from the shared drug list, capped to Sarvam's limits."""
    source = Path(path or _env("SARVAM_KEYTERMS_FILE", "")).resolve() if path or _env(
        "SARVAM_KEYTERMS_FILE", ""
    ) else Path(__file__).resolve().parents[2] / "data" / "drugs.json"
    try:
        drugs = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []

    terms: list[str] = []
    seen: set[str] = set()
    for drug in drugs if isinstance(drugs, list) else []:
        if not isinstance(drug, dict):
            continue
        candidates = [drug.get("brand"), *(drug.get("aliases") or [])]
        for candidate in candidates:
            term = str(candidate or "").strip()
            key = term.lower()
            if term and len(term) <= 64 and key not in seen:
                seen.add(key)
                terms.append(term)
            if len(terms) >= 50:
                return terms
    return terms


def _extension(mime: str | None) -> str:
    return _EXTENSIONS.get((mime or "").lower().split(";")[0].strip(), "wav")


def _confidence(payload: dict[str, Any], fallback: float = 0.9) -> float:
    for key in ("confidence", "language_probability"):
        value = payload.get(key)
        if isinstance(value, (int, float)):
            return max(0.0, min(1.0, float(value)))
    return fallback


def _error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except Exception:
        return (response.text or f"HTTP {response.status_code}")[:300]
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict) and error.get("message"):
        return str(error["message"])[:300]
    if isinstance(payload, dict) and payload.get("detail"):
        return str(payload["detail"])[:300]
    return (response.text or f"HTTP {response.status_code}")[:300]


async def _request(
    client: httpx.AsyncClient, method: str, url: str, **kwargs: Any
) -> httpx.Response:
    """One retry for transient Sarvam failures; never retry 400/403."""
    for attempt in range(2):
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.TimeoutException:
            if attempt:
                raise
            await asyncio.sleep(1.0)
            continue
        if response.status_code in {429, 500, 502, 503, 504} and not attempt:
            await asyncio.sleep(1.0)
            continue
        if response.status_code >= 400:
            raise RuntimeError(f"Sarvam STT HTTP {response.status_code}: {_error_message(response)}")
        return response
    raise RuntimeError("Sarvam STT request failed after retry")


def _segments_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    segments = payload.get("segments")
    if isinstance(segments, list) and segments:
        return [item for item in segments if isinstance(item, dict)]
    timestamps = payload.get("timestamps")
    if isinstance(timestamps, dict):
        words = timestamps.get("words") or []
        starts = timestamps.get("start_time_seconds") or []
        ends = timestamps.get("end_time_seconds") or []
        if words:
            return [
                {
                    "text": words[index],
                    "start": starts[index] if index < len(starts) else 0.0,
                    "end": ends[index] if index < len(ends) else 0.0,
                }
                for index in range(len(words))
            ]
    return []


def parse_rest_response(payload: dict[str, Any], offset_ms: int = 0) -> list[STTSegment]:
    """Convert a REST response into provider segments (speaker stays unknown)."""
    transcript = str(payload.get("transcript") or "").strip()
    if not transcript:
        return []
    language = response_language(payload.get("language_code"), transcript)
    confidence = _confidence(payload)
    result: list[STTSegment] = []
    for item in _segments_from_payload(payload):
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        start = int(float(item.get("start") or 0.0) * 1000) + offset_ms
        end = int(float(item.get("end") or 0.0) * 1000) + offset_ms
        result.append(
            STTSegment(
                speaker=infer_rest_speaker(text),
                text=text,
                language=response_language(payload.get("language_code"), text)
                if language == "mixed"
                else language,
                confidence=confidence,
                start_ms=start,
                end_ms=max(end, start + 1),
            )
        )
    if result:
        return result
    return [
        STTSegment(
            speaker=infer_rest_speaker(transcript),
            text=transcript,
            language=language,
            confidence=confidence,
            start_ms=offset_ms,
            end_ms=offset_ms + 5000,
        )
    ]


def normalize_speaker_id(raw: Any) -> str:
    """SPEAKER_00, speaker 1 and 0 all become '0'/'1'."""
    digits = re.sub(r"\D", "", str(raw or ""))
    return str(int(digits)) if digits else ""


def infer_rest_speaker(text: str) -> Literal["doctor", "patient", "unknown"]:
    """Best-effort live label; ambiguous turns stay unknown for the doctor to fix."""
    value = str(text or "")
    if _DOCTOR_ADDRESS.search(value):
        return "patient"
    if _DOCTOR_SPEECH_CUES.search(value) or _DOCTOR_CUES.search(value):
        return "doctor"
    patient_hits = len(_PATIENT_CUES.findall(value))
    if patient_hits:
        return "patient"
    return "unknown"


def infer_doctor_speaker(entries: list[dict[str, Any]]) -> str:
    """Infer which Sarvam speaker ID is the doctor.

    Any voice that says "doctor"/"doc" is the patient addressing the doctor,
    so the doctor is a different voice. With no such cue, the first voice is
    treated as the doctor (the usual consultation order). Returns "" when the
    patient is the only voice, so no segment is falsely promoted to doctor.
    """
    if not entries:
        return ""
    pairs = [
        (
            normalize_speaker_id(entry.get("speaker_id")),
            str(entry.get("transcript") or entry.get("text") or ""),
        )
        for entry in entries
    ]
    ids = [speaker_id for speaker_id, _text in pairs if speaker_id]
    if not ids:
        return ""

    patient_ids = [
        speaker_id
        for speaker_id, text in pairs
        if speaker_id and _DOCTOR_ADDRESS.search(text)
    ]
    if patient_ids:
        return next((speaker_id for speaker_id in ids if speaker_id not in patient_ids), "")

    first_text = pairs[0][1]
    if _GREETING_TO_DOCTOR.search(first_text):
        return next((speaker_id for speaker_id in ids if speaker_id != ids[0]), "")
    return ids[0]


def parse_diarized_response(
    payload: dict[str, Any], doctor_speaker: Any = "auto"
) -> list[STTSegment]:
    """Map Sarvam speaker IDs to doctor/patient using the agreed CLI/API flag.

    ``doctor_speaker='auto'`` labels each turn independently: addressing
    "doctor"/"doc" is patient, doctor instructions are doctor, and only then is
    the diarized speaker ID used. Explicit speaker IDs always win.
    """
    entries_raw = (payload.get("diarized_transcript") or {}).get("entries") or []
    entries = [item for item in entries_raw if isinstance(item, dict)]
    if not entries:
        return parse_rest_response(payload)

    all_ids: list[str] = []
    for entry in entries:
        speaker_id = normalize_speaker_id(entry.get("speaker_id"))
        if speaker_id and speaker_id not in all_ids:
            all_ids.append(speaker_id)

    requested = str(doctor_speaker).strip().lower()
    auto_roles = requested in {"auto", "", "none"}
    if auto_roles:
        doctor_id = infer_doctor_speaker(entries)
    elif requested in {"0", "speaker_0", "speaker0"}:
        doctor_id = "0"
    elif requested in {"1", "speaker_1", "speaker1"}:
        doctor_id = "1"
    else:
        doctor_id = normalize_speaker_id(requested)

    confidence = _confidence(payload)
    result: list[STTSegment] = []
    for entry in entries:
        text = str(entry.get("transcript") or entry.get("text") or "").strip()
        if not text:
            continue
        speaker_id = normalize_speaker_id(entry.get("speaker_id"))
        speaker: Literal["doctor", "patient", "unknown"]
        if auto_roles and _DOCTOR_ADDRESS.search(text):
            # User rule: addressing "doctor"/"doc" means this voice is patient.
            speaker = "patient"
        elif auto_roles and (
            _DOCTOR_SPEECH_CUES.search(text) or _DOCTOR_CUES.search(text)
        ):
            # Doctor instructions override a shared/mis-mapped speaker ID.
            speaker = "doctor"
        elif speaker_id and speaker_id == doctor_id:
            speaker = "doctor"
        elif speaker_id and len(all_ids) <= 2:
            speaker = "patient"
        else:
            speaker = "unknown"
        start = int(float(entry.get("start_time_seconds") or entry.get("start") or 0.0) * 1000)
        end = int(float(entry.get("end_time_seconds") or entry.get("end") or 0.0) * 1000)
        result.append(
            STTSegment(
                speaker=speaker,
                text=text,
                language=response_language(payload.get("language_code"), text),
                confidence=confidence,
                start_ms=start,
                end_ms=max(end, start + 1),
            )
        )
    return result


class SarvamSTT:
    """Live 5-second chunk transcription via the REST endpoint."""

    def __init__(self, model: str | None = None, mode: str | None = None) -> None:
        self.model = model or _env("SARVAM_STT_MODEL", "saaras:v4")
        self.mode = mode or _env("SARVAM_STT_MODE", "codemix")
        if self.mode not in _MODES:
            raise RuntimeError(f"Unsupported SARVAM_STT_MODE: {self.mode}")
        self.timeout = float(_env("SARVAM_STT_TIMEOUT", "30"))
        self.keyterms = load_keyterms()

    async def transcribe_chunk(
        self, audio: bytes, mime: str, hint_lang: str | None
    ) -> list[STTSegment]:
        if not audio:
            return []
        form: dict[str, Any] = {
            "model": self.model,
            "mode": self.mode,
            "timestamp_granularity": "segment",
        }
        language_code = normalize_language(hint_lang)
        if language_code:
            form["language_code"] = language_code
        if self.keyterms:
            form["keyterms"] = json.dumps(self.keyterms, ensure_ascii=False)
        clean_mime = (mime or "").split(";", 1)[0].strip().lower()
        filename = f"chunk.{_extension(clean_mime)}"
        files = {"file": (filename, audio, clean_mime or "application/octet-stream")}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await _request(
                client,
                "POST",
                _REST_URL,
                headers=_headers(),
                data=form,
                files=files,
            )
        return parse_rest_response(response.json())


class SarvamBatchSTT:
    """Full-file transcription with Sarvam batch speaker diarization."""

    def __init__(
        self,
        *,
        model: str | None = None,
        mode: str | None = None,
        num_speakers: int = 2,
        poll_interval: float = 2.0,
        timeout: float = 300.0,
    ) -> None:
        self.model = model or _env("SARVAM_STT_MODEL", "saaras:v4")
        self.mode = mode or _env("SARVAM_STT_MODE", "codemix")
        if self.mode not in _MODES:
            raise RuntimeError(f"Unsupported SARVAM_STT_MODE: {self.mode}")
        self.num_speakers = num_speakers
        self.poll_interval = poll_interval
        self.timeout = timeout
        self.keyterms = load_keyterms()
        self.last_job_id: str | None = None
        self.last_doctor_speaker: str = ""

    async def transcribe_file(
        self,
        audio: bytes,
        filename: str,
        mime: str,
        hint_lang: str | None = None,
        doctor_speaker: Any = "auto",
    ) -> list[STTSegment]:
        if not audio:
            return []
        headers = _headers()
        parameters: dict[str, Any] = {
            "model": self.model,
            "mode": self.mode,
            "with_diarization": True,
            "num_speakers": self.num_speakers,
            "timestamp_granularity": "segment",
        }
        language_code = normalize_language(hint_lang)
        if language_code:
            parameters["language_code"] = language_code
        if self.keyterms:
            parameters["keyterms"] = self.keyterms

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            init_response = await _request(
                client,
                "POST",
                _JOB_URL,
                headers=headers,
                json={"job_parameters": parameters},
            )
            job_id = str(init_response.json().get("job_id") or "")
            if not job_id:
                raise RuntimeError("Sarvam batch job did not return a job_id")
            self.last_job_id = job_id

            upload_response = await _request(
                client,
                "POST",
                f"{_JOB_URL}/upload-files",
                headers=headers,
                json={"job_id": job_id, "files": [filename]},
            )
            upload_url = _signed_url(upload_response.json(), filename)
            await _request(
                client,
                "PUT",
                upload_url,
                headers={"x-ms-blob-type": "BlockBlob", "Content-Type": mime},
                content=audio,
            )
            await _request(client, "POST", f"{_JOB_URL}/{job_id}/start", headers=headers)

            status = await self._wait(client, headers, job_id)
            output_names = _output_files(status)
            if not output_names:
                raise RuntimeError("Sarvam batch job completed without an output file")
            download_response = await _request(
                client,
                "POST",
                f"{_JOB_URL}/download-files",
                headers=headers,
                json={"job_id": job_id, "files": output_names},
            )
            payloads = []
            for output_name in output_names:
                download_url = _signed_url(download_response.json(), output_name)
                result = await _request(client, "GET", download_url)
                payloads.append(result.json())

        combined: dict[str, Any] = {}
        for payload in payloads:
            if not isinstance(payload, dict):
                continue
            entries = (payload.get("diarized_transcript") or {}).get("entries") or []
            combined.setdefault("diarized_transcript", {}).setdefault("entries", []).extend(
                entry for entry in entries if isinstance(entry, dict)
            )
            combined["transcript"] = (
                str(combined.get("transcript") or "") + str(payload.get("transcript") or "")
            ).strip()
            combined["language_code"] = combined.get("language_code") or payload.get("language_code")
            combined["language_probability"] = payload.get("language_probability")
        if doctor_speaker not in {None, "", "auto"}:
            self.last_doctor_speaker = str(normalize_speaker_id(doctor_speaker))
        else:
            self.last_doctor_speaker = infer_doctor_speaker(
                combined.get("diarized_transcript", {}).get("entries", [])
            )
        return parse_diarized_response(combined, doctor_speaker)

    async def _wait(
        self, client: httpx.AsyncClient, headers: dict[str, str], job_id: str
    ) -> dict[str, Any]:
        import time

        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            response = await _request(
                client, "GET", f"{_JOB_URL}/{job_id}/status", headers=headers
            )
            status = response.json()
            state = str(status.get("job_state") or "").lower()
            if state in {"completed", "partiallycompleted"}:
                return status
            if state == "failed":
                raise RuntimeError(f"Sarvam batch job failed: {status.get('error_message') or 'unknown error'}")
            await asyncio.sleep(self.poll_interval)
        raise TimeoutError(f"Sarvam batch job {job_id} did not finish in {self.timeout:.0f}s")


def _signed_url(payload: dict[str, Any], name: str) -> str:
    urls = payload.get("upload_urls") or payload.get("download_urls") or {}
    item = urls.get(name) if isinstance(urls, dict) else None
    if isinstance(item, dict):
        url = item.get("file_url")
    elif isinstance(item, str):
        url = item
    else:
        url = None
    if not url:
        raise RuntimeError(f"Sarvam returned no URL for {name}")
    return str(url)


def _output_files(status: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for detail in status.get("job_details") or []:
        if not isinstance(detail, dict) or detail.get("state") not in {None, "Success"}:
            continue
        for output in detail.get("outputs") or []:
            name = output.get("file_name") if isinstance(output, dict) else None
            if name and name not in names:
                names.append(str(name))
    return names
