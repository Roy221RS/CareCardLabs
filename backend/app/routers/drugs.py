"""Drug lookup for voice-added medicines (plan .md section 7)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.pipeline.drug_matcher import match_drug
from app.schemas import DrugMatch

router = APIRouter()


@router.get("/drugs/match", response_model=DrugMatch)
def match_medicine_name(query: str) -> DrugMatch:
    """Resolve a spoken brand/alias against the demo drug dictionary.

    DECISION: the voice parser (Member C) sends the parsed name here before
    adding a medicine with ``source: doctor_command``.
    """
    result = match_drug(query)
    if result is None:
        raise HTTPException(status_code=404, detail="No drug matched")
    return DrugMatch.model_validate(result)
