"""Care-card audio endpoint and version-based cache (plan .md section 8)."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from sqlmodel import Session

from app.audit import log_action
from app.db import SessionLocal, get_session
from app.models import CareCard as CareCardRow
from app.models import Consultation as ConsultationRow
from app.provider_bridge import get_tts, tts_is_configured
from app.schemas import CareCard
from app.tts_script import build_script

router = APIRouter()
_DEFAULT_AUDIO_DIR = Path(__file__).resolve().parents[2] / "data" / "audio"
AUDIO_DIR = Path(os.environ.get("CARECARD_AUDIO_DIR") or _DEFAULT_AUDIO_DIR)
_TTS_UNAVAILABLE = "TTS unavailable — browser voice can be used"


def cache_path(card_id: int, version: int) -> Path:
    return AUDIO_DIR / f"{card_id}_{version}.mp3"


def _store_audio(card: CareCardRow, script: str, audio: bytes, path: Path) -> None:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    path.write_bytes(audio)
    card.audio_path = str(path)


async def pregenerate_audio(card_id: int) -> None:
    """Warm the cache right after approval; failures leave browser fallback."""
    if not tts_is_configured():
        return
    with SessionLocal() as session:
        card = session.get(CareCardRow, card_id)
        if card is None:
            return
        path = cache_path(int(card.id), card.version)
        if path.exists():
            return
        try:
            provider = get_tts()
            if not provider.supports(card.language):
                return
            script = build_script(CareCard.model_validate(card.content_json))
            audio = await provider.synthesize(script, card.language)
            if not audio:
                return
            _store_audio(card, script, audio, path)
            log_action(
                session,
                card.consultation_id,
                "tts_generated",
                after={"version": card.version, "characters": len(script)},
            )
            session.add(card)
            session.commit()
        except Exception:
            return


@router.get("/care-cards/{care_card_id}/audio")
async def care_card_audio(
    care_card_id: int, session: Session = Depends(get_session)
) -> Response:
    card = session.get(CareCardRow, care_card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Care card not found")
    consultation = session.get(ConsultationRow, card.consultation_id)
    # DECISION: patient-facing audio stays behind approval, like WhatsApp text.
    if consultation is None or consultation.status != "approved":
        raise HTTPException(status_code=409, detail="Care card is not approved")

    path = cache_path(care_card_id, card.version)
    if path.exists():
        # DECISION: no new provider call for an unchanged card (cache AC).
        card.audio_path = str(path)
        session.add(card)
        session.commit()
        return FileResponse(path, media_type="audio/mpeg")

    if not tts_is_configured():
        raise HTTPException(status_code=503, detail=_TTS_UNAVAILABLE)
    try:
        provider = get_tts()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=_TTS_UNAVAILABLE) from exc
    try:
        supported = provider.supports(card.language)
    except Exception:
        supported = False
    if not supported:
        raise HTTPException(
            status_code=404, detail=f"TTS not available for language {card.language}"
        )

    script = build_script(CareCard.model_validate(card.content_json))
    try:
        audio = await provider.synthesize(script, card.language)
    except Exception as exc:
        # Frontend falls back to browser speechSynthesis on any failure.
        raise HTTPException(status_code=503, detail=f"{_TTS_UNAVAILABLE} ({exc})") from exc
    if not audio:
        raise HTTPException(status_code=503, detail=_TTS_UNAVAILABLE)

    _store_audio(card, script, audio, path)
    log_action(
        session,
        card.consultation_id,
        "tts_generated",
        after={"version": card.version, "characters": len(script)},
    )
    session.add(card)
    session.commit()
    return Response(content=audio, media_type="audio/mpeg")
