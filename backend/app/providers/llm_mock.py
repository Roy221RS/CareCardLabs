"""Deterministic LLM stub for the three demo scripts (no API key needed).

The hand-written Ramesh extraction is the frozen fixture in
``shared/fixtures/``. Source IDs are resolved against the *actual* segment IDs
passed in by the API, so doctor edits, filtering and database IDs cannot break
the citations.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "shared"
    / "fixtures"
    / "extraction_hinglish_fever_penicillin.json"
)

_SCRIPT_BY_PATIENT = {
    "Ramesh Kumar": "hinglish_fever_penicillin",
    "Ananya Gowda": "kanglish_child_fever",
    "Lakshmi Devi": "hinglish_duplicate_paracetamol",
}

_OTHER_SOAPS: dict[str, dict[str, Any]] = {
    "kanglish_child_fever": {
        "subjective": {
            "chief_complaint": "Fever for two days",
            "symptoms": [
                {
                    "id": "sym1",
                    "name": "Fever",
                    "duration": "2 days",
                    "source_segment_ids": [1],
                }
            ],
            "history_notes": None,
        },
        "objective": {
            "vitals": [
                {
                    "id": "vit1",
                    "name": "Temperature",
                    "value": "102",
                    "unit": "°F",
                    "source_segment_ids": [3],
                }
            ],
            "findings": [],
        },
        "assessment": {
            "provisional_diagnosis": "Viral fever",
            "icd10_suggested": {
                "code": "B34.9",
                "label": "Viral infection, unspecified",
                "is_suggestion": True,
            },
            "source_segment_ids": [2],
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
                    "corrected": {
                        "field": "frequency",
                        "previous": "twice daily",
                        "final": "thrice daily",
                    },
                    "source_segment_ids": [4],
                }
            ],
            "lab_orders": [],
            "follow_up": "After 3 days if fever persists",
            "advice": ["Drink plenty of water", "Rest"],
        },
        "missing_fields": ["objective.findings", "plan.lab_orders"],
    },
    "hinglish_duplicate_paracetamol": {
        "subjective": {
            "chief_complaint": "Headache and fever",
            "symptoms": [
                {
                    "id": "sym1",
                    "name": "Fever",
                    "duration": "2 days",
                    "source_segment_ids": [1],
                }
            ],
            "history_notes": None,
        },
        "objective": {
            "vitals": [
                {
                    "id": "vit1",
                    "name": "Temperature",
                    "value": "99",
                    "unit": "°F",
                    "source_segment_ids": [3],
                }
            ],
            "findings": [],
        },
        "assessment": {
            "provisional_diagnosis": "Viral fever",
            "icd10_suggested": {
                "code": "B34.9",
                "label": "Viral infection, unspecified",
                "is_suggestion": True,
            },
            "source_segment_ids": [2],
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
                    "corrected": None,
                    "source_segment_ids": [4],
                }
            ],
            "lab_orders": [],
            "follow_up": "After 3 days if fever persists",
            "advice": ["Drink plenty of water", "Rest"],
        },
        "missing_fields": ["objective.findings", "plan.lab_orders"],
    },
}

_EMPTY_SOAP: dict[str, Any] = {
    "subjective": {"chief_complaint": None, "symptoms": [], "history_notes": None},
    "objective": {"vitals": [], "findings": []},
    "assessment": {
        "provisional_diagnosis": None,
        "icd10_suggested": None,
        "source_segment_ids": [],
    },
    "plan": {
        "medicines": [],
        "lab_orders": [],
        "follow_up": None,
        "advice": [],
    },
    "missing_fields": [
        "subjective.chief_complaint",
        "objective.vitals",
        "assessment.provisional_diagnosis",
        "plan.medicines",
    ],
}

_WORDING: dict[str, dict[str, dict[str, Any]]] = {
    "hinglish_fever_penicillin": {
        "hi": {
            "greeting": "नमस्ते, रमेश जी। आज की दवाओं की जानकारी नीचे दी गई है।",
            "diet": ["हल्का और गरम भोजन करें", "मसालेदार भोजन से बचें"],
            "rest": "आराम करें और थकान न करें।",
            "hydration": "दिन में 8-10 गिलास पानी पिएँ।",
            "red_flags": [
                "अगर सांस लेने में कठिनाई हो तो तुरंत अस्पताल जाएँ",
                "अगर बुखार तीन दिन से ज़्यादा रहे तो डॉक्टर से मिलें",
            ],
            "follow_up": "3 दिन बाद फिर से मिलें।",
            "instructions": {
                "med1": "भोजन के बाद लें।",
                "med2": "भोजन के बाद लें।",
            },
        },
        "kn": {
            "greeting": "ನಮಸ್ಕಾರ, ರಮೇಶ್ ಅವರ ಆರೈಕೆ ಕಾರ್ಡ್",
            "diet": ["ಸುಲಭವಾದ ಗರಂ ಆಹಾರ ಸೇವಿಸಿ", "ಮಸಾಲೆಯುಕ್ತ ಆಹಾರ ತಪ್ಪಿಸಿ"],
            "rest": "ಸಾಕಷ್ಟು ವಿಶ್ರಾಂತಿ ಪಡೆಯಿರಿ.",
            "hydration": "ದಿನಕ್ಕೆ 8-10 ಗ್ಲಾಸ್ ನೀರು ಕುಡಿಯಿರಿ.",
            "red_flags": ["ಉಸಿರಾಟದ ತೊಂದರೆಯಾದರೆ ತಕ್ಷಣ ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ"],
            "follow_up": "3 ದಿನಗಳ ನಂತರ ಮತ್ತೆ ಭೇಟಿ ಮಾಡಿ.",
            "instructions": {"med1": "ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ.", "med2": "ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ."},
        },
    },
    "kanglish_child_fever": {
        "kn": {
            "greeting": "ನಮಸ್ಕಾರ, ಅನನ್ಯಾಳ ಆರೈಕೆ ಕಾರ್ಡ್",
            "diet": ["ಸುಲಭವಾದ ಗರಂ ಆಹಾರ ನೀಡಿ", "ಮಸಾಲೆಯುಕ್ತ ಆಹಾರ ತಪ್ಪಿಸಿ"],
            "rest": "ಸಾಕಷ್ಟು ವಿಶ್ರಾಂತಿ ನೀಡಿ.",
            "hydration": "ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಸಿ.",
            "red_flags": [
                "ಜ್ವರ ಹೆಚ್ಚಾದರೆ ಅಥವಾ ಉಸಿರಾಟದ ತೊಂದರೆಯಾದರೆ ತಕ್ಷಣ ವೈದ್ಯರನ್ನು ಭೇಟಿ ಮಾಡಿ"
            ],
            "follow_up": "3 ದಿನಗಳ ನಂತರ ಮತ್ತೆ ಭೇಟಿ ಮಾಡಿ.",
            "instructions": {"med1": "ಊಟದ ನಂತರ ನೀಡಿ."},
        },
        "hi": {
            "greeting": "नमस्ते, अनन्या के लिए देखभाल कार्ड",
            "diet": ["हल्का गरम भोजन दें", "मसालेदार भोजन से बचें"],
            "rest": "पर्याप्त आराम दें।",
            "hydration": "खूब पानी पिलाएँ।",
            "red_flags": ["बुखार बढ़े या सांस में तकलीफ हो तो तुरंत डॉक्टर से मिलें"],
            "follow_up": "3 दिन बाद फिर से मिलें।",
            "instructions": {"med1": "भोजन के बाद दें।"},
        },
    },
    "hinglish_duplicate_paracetamol": {
        "hi": {
            "greeting": "नमस्ते, लक्ष्मी जी। अपनी दवाओं की जानकारी नीचे दी गई है।",
            "diet": ["हल्का भोजन करें", "मसालेदार भोजन से बचें"],
            "rest": "आराम करें।",
            "hydration": "दिन में 8-10 गिलास पानी पिएँ।",
            "red_flags": ["बुखार बढ़ जाए तो तुरंत डॉक्टर से मिलें"],
            "follow_up": "3 दिन बाद फिर से मिलें।",
            "instructions": {"med1": "भोजन के बाद लें।"},
        },
        "kn": {
            "greeting": "ನಮಸ್ಕಾರ, ಲಕ್ಷ್ಮೀ ಅವರ ಆರೈಕೆ ಕಾರ್ಡ್",
            "diet": ["ಸುಲಭವಾದ ಆಹಾರ ಸೇವಿಸಿ"],
            "rest": "ವಿಶ್ರಾಂತಿ ಪಡೆಯಿರಿ.",
            "hydration": "ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಯಿರಿ.",
            "red_flags": ["ಜ್ವರ ಹೆಚ್ಚಾದರೆ ತಕ್ಷಣ ವೈದ್ಯರನ್ನು ಭೇಟಿ ಮಾಡಿ"],
            "follow_up": "3 ದಿನಗಳ ನಂತರ ಮತ್ತೆ ಭೇಟಿ ಮಾಡಿ.",
            "instructions": {"med1": "ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ."},
        },
    },
}

_DEFAULT_WORDING: dict[str, Any] = {
    "greeting": "Here is your care card.",
    "diet": ["Eat light food"],
    "rest": "Take rest.",
    "hydration": "Drink plenty of water.",
    "red_flags": ["Contact your doctor if you feel worse"],
    "follow_up": "Follow up as advised by your doctor.",
    "instructions": {},
}


def _normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def _ids_for(hint: str, segments: list[dict[str, Any]]) -> list[int]:
    needle = _normalize(hint)
    if not needle:
        return []
    for segment in segments:
        text = _normalize(segment.get("clean_text") or segment.get("raw_text") or "")
        if needle in text:
            segment_id = segment.get("id")
            return [int(segment_id)] if segment_id is not None else []
    return []


def _remap_sources(
    node: Any, segments: list[dict[str, Any]], inherited_hint: str | None = None
) -> Any:
    if isinstance(node, list):
        return [_remap_sources(item, segments, inherited_hint) for item in node]
    if not isinstance(node, dict):
        return node

    hint = inherited_hint
    if "value" in node and "name" in node and "unit" in node:
        hint = str(node["value"])
    elif "brand" in node:
        hint = str(node["brand"])
    elif "name" in node:
        hint = str(node["name"])
    elif node.get("provisional_diagnosis"):
        hint = str(node["provisional_diagnosis"])
    elif node.get("chief_complaint"):
        hint = str(node["chief_complaint"])

    result: dict[str, Any] = {}
    for key, value in node.items():
        if key == "source_segment_ids":
            result[key] = _ids_for(hint or "", segments)
        else:
            result[key] = _remap_sources(value, segments, hint)
    return result


def _infer_script_id(payload: dict[str, Any]) -> str | None:
    patient = payload.get("patient") or {}
    name = str(patient.get("name") or "")
    if name in _SCRIPT_BY_PATIENT:
        return _SCRIPT_BY_PATIENT[name]
    text = " ".join(
        str(segment.get("clean_text") or "") for segment in payload.get("segments", [])
    ).lower()
    if "augmentin" in text:
        return "hinglish_fever_penicillin"
    if "magu" in text:
        return "kanglish_child_fever"
    if "sar dard" in text:
        return "hinglish_duplicate_paracetamol"
    return None


def _wording(script_id: str | None, language: str) -> dict[str, Any]:
    table = _WORDING.get(script_id or "", {})
    data = table.get(language) or table.get("en") or _DEFAULT_WORDING
    return copy.deepcopy(data)


class MockLLM:
    async def extract(
        self,
        system_prompt: str,
        user_payload: dict[str, Any],
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        script_id = _infer_script_id(user_payload)
        if user_payload.get("kind") == "care_card":
            return _wording(script_id, str(user_payload.get("language") or "en"))

        segments = list(user_payload.get("segments") or [])
        if script_id == "hinglish_fever_penicillin" and _FIXTURE_PATH.is_file():
            template = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))
        else:
            template = _OTHER_SOAPS.get(script_id or "", _EMPTY_SOAP)
        return _remap_sources(copy.deepcopy(template), segments)
