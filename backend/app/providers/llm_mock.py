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
_FIXTURES = {
    "hinglish_fever_penicillin": _FIXTURE_PATH,
    "hinglish_complete_soap": _FIXTURE_PATH.parent
    / "extraction_hinglish_complete_soap.json",
    "kanglish_complete_soap": _FIXTURE_PATH.parent
    / "extraction_kanglish_complete_soap.json",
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
            "follow_up": None,
            "follow_up_source_segment_ids": [],
            "advice": [
                {
                    "id": "adv_hydration",
                    "text": "Magu ge neeru kudisali",
                    "category": "hydration",
                    "source_segment_ids": [6],
                },
                {
                    "id": "adv_rest",
                    "text": "rest madli",
                    "category": "rest",
                    "source_segment_ids": [6],
                },
                {
                    "id": "adv_red_flag",
                    "text": "Jwara jasi iddre turtu banni",
                    "category": "red_flag",
                    "source_segment_ids": [6],
                },
            ],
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
            "follow_up": None,
            "follow_up_source_segment_ids": [],
            "advice": [
                {
                    "id": "adv_hydration",
                    "text": "Paani piyo",
                    "category": "hydration",
                    "source_segment_ids": [6],
                },
                {
                    "id": "adv_rest",
                    "text": "rest karo",
                    "category": "rest",
                    "source_segment_ids": [6],
                },
                {
                    "id": "adv_red_flag",
                    "text": "Fever badh jaye toh turant aana",
                    "category": "red_flag",
                    "source_segment_ids": [6],
                },
            ],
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
        "follow_up_source_segment_ids": [],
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
            "advice": {
                "adv_hydration": "दिन में पर्याप्त पानी पिएँ।",
                "adv_rest": "आराम करें और थकान न करें।",
                "adv_red_flag": "अगर सांस लेने में कठिनाई हो तो तुरंत आएँ।",
            },
            "instructions": {
                "med1": "भोजन के बाद लें।",
                "med2": "भोजन के बाद लें।",
            },
        },
        "kn": {
            "advice": {
                "adv_hydration": "ದಿನಕ್ಕೆ ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಯಿರಿ.",
                "adv_rest": "ಸಾಕಷ್ಟು ವಿಶ್ರಾಂತಿ ಪಡೆಯಿರಿ.",
                "adv_red_flag": "ಉಸಿರಾಟದ ತೊಂದರೆಯಾದರೆ ತಕ್ಷಣ ಬನ್ನಿ.",
            },
            "instructions": {"med1": "ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ.", "med2": "ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ."},
        },
        "en": {
            "advice": {
                "adv_hydration": "Drink plenty of water.",
                "adv_rest": "Get adequate rest.",
                "adv_red_flag": "Come immediately if you have trouble breathing.",
            },
            "instructions": {"med1": "After food.", "med2": "After food."},
        },
    },
    "kanglish_child_fever": {
        "kn": {
            "advice": {
                "adv_hydration": "ಮಗುವಿಗೆ ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಸಿ.",
                "adv_rest": "ಸಾಕಷ್ಟು ವಿಶ್ರಾಂತಿ ನೀಡಿ.",
                "adv_red_flag": "ಜ್ವರ ಹೆಚ್ಚಾದರೆ ತಕ್ಷಣ ಬನ್ನಿ.",
            },
            "instructions": {"med1": "ಊಟದ ನಂತರ ನೀಡಿ."},
        },
        "hi": {
            "advice": {
                "adv_hydration": "बच्चे को खूब पानी पिलाएँ।",
                "adv_rest": "पर्याप्त आराम दें।",
                "adv_red_flag": "बुखार बढ़े तो तुरंत आएँ।",
            },
            "instructions": {"med1": "भोजन के बाद दें।"},
        },
        "en": {
            "advice": {
                "adv_hydration": "Give the child plenty of water.",
                "adv_rest": "Give plenty of rest.",
                "adv_red_flag": "Come immediately if the fever increases.",
            },
            "instructions": {"med1": "After food."},
        },
    },
    "hinglish_duplicate_paracetamol": {
        "hi": {
            "advice": {
                "adv_hydration": "दिन में पर्याप्त पानी पिएँ।",
                "adv_rest": "आराम करें।",
                "adv_red_flag": "बुखार बढ़ जाए तो तुरंत आएँ।",
            },
            "instructions": {"med1": "भोजन के बाद लें।"},
        },
        "kn": {
            "advice": {
                "adv_hydration": "ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಯಿರಿ.",
                "adv_rest": "ವಿಶ್ರಾಂತಿ ಪಡೆಯಿರಿ.",
                "adv_red_flag": "ಜ್ವರ ಹೆಚ್ಚಾದರೆ ತಕ್ಷಣ ಬನ್ನಿ.",
            },
            "instructions": {"med1": "ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ."},
        },
        "en": {
            "advice": {
                "adv_hydration": "Drink plenty of water.",
                "adv_rest": "Get adequate rest.",
                "adv_red_flag": "Come immediately if the fever increases.",
            },
            "instructions": {"med1": "After food."},
        },
    },
    "hinglish_complete_soap": {
        "hi": {
            "advice": {
                "adv_diet": "हल्का, गरम भोजन करें और मसालेदार भोजन से बचें।",
                "adv_rest": "तीन दिन तक आराम करें।",
                "adv_hydration": "दिन में पर्याप्त पानी पिएँ।",
                "adv_red_flag": "अगर सांस लेने में कठिनाई हो या बुखार 103 से ऊपर जाए तो तुरंत आएँ।",
                "adv_follow_up": "तीन दिन बाद फ़ॉलो-अप के लिए वापस आएँ।",
            },
            "instructions": {
                "med_azithral": "भोजन के बाद लें।",
                "med_dolo": "भोजन के बाद लें।",
            },
        },
        "kn": {
            "advice": {
                "adv_diet": "ಮೃದುವಾದ ಬಿಸಿ ಆಹಾರ ತಿನ್ನಿರಿ, ಮಸಾಲೆಯುಕ್ತ ಆಹಾರ ತಪ್ಪಿಸಿರಿ.",
                "adv_rest": "ಮೂರು ದಿನ ವಿಶ್ರಾಂತಿ ಪಡೆಯಿರಿ.",
                "adv_hydration": "ದಿನಕ್ಕೆ ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಯಿರಿ.",
                "adv_red_flag": "ಉಸಿರಾಟದ ತೊಂದರೆ ಅಥವಾ 103 ಕ್ಕಿಂತ ಹೆಚ್ಚು ಜ್ವರ ಬಂದರೆ ತಕ್ಷಣ ಬನ್ನಿ.",
                "adv_follow_up": "ಮೂರು ದಿನಗಳ ನಂತರ ಫಾಲೋ-ಅಪ್‍ಗೆ ಬನ್ನಿ.",
            },
            "instructions": {
                "med_azithral": "ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ.",
                "med_dolo": "ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ.",
            },
        },
        "en": {
            "advice": {
                "adv_diet": "Eat soft, warm food and avoid spicy food for three days.",
                "adv_rest": "Rest for three days.",
                "adv_hydration": "Drink plenty of water during the day.",
                "adv_red_flag": "Come immediately if you have trouble breathing or fever above 103.",
                "adv_follow_up": "Come back after three days for follow-up.",
            },
            "instructions": {
                "med_azithral": "After food.",
                "med_dolo": "After food.",
            },
        },
    },
    "kanglish_complete_soap": {
        "hi": {
            "advice": {
                "adv_diet": "नरम भोजन करें, मसालेदार भोजन से बचें और दिन में पर्याप्त पानी पिएँ।",
                "adv_rest": "तीन दिन तक आराम करें।",
                "adv_hydration": "दिन में पर्याप्त पानी पिएँ।",
                "adv_red_flag": "अगर बुखार 103 से ऊपर जाए या सांस लेने में कठिनाई हो तो तुरंत आएँ।",
                "adv_follow_up": "तीन दिन बाद फ़ॉलो-अप के लिए वापस आएँ।",
            },
            "instructions": {
                "med_telma": "सुबह, भोजन के बाद लें।",
                "med_dolo": "भोजन के बाद लें।",
            },
        },
        "kn": {
            "advice": {
                "adv_diet": "ಮೃದುವಾದ ಆಹಾರ ತಿನ್ನಿರಿ, ಮಸಾಲೆಯುಕ್ತ ಆಹಾರ ತಪ್ಪಿಸಿರಿ ಮತ್ತು ದಿನಕ್ಕೆ ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಯಿರಿ.",
                "adv_rest": "ಮೂರು ದಿನ ವಿಶ್ರಾಂತಿ ಪಡೆಯಿರಿ.",
                "adv_hydration": "ದಿನಕ್ಕೆ ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಯಿರಿ.",
                "adv_red_flag": "ಜ್ವರ 103 ಕ್ಕಿಂತ ಹೆಚ್ಚಾದರೆ ಅಥವಾ ಉಸಿರಾಟದ ತೊಂದರೆಯಾದರೆ ತಕ್ಷಣ ಬನ್ನಿ.",
                "adv_follow_up": "ಮೂರು ದಿನಗಳ ನಂತರ ಫಾಲೋ-ಅಪ್‍ಗೆ ಬನ್ನಿ.",
            },
            "instructions": {
                "med_telma": "ಬೆಳಿಗ್ಗೆ, ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ.",
                "med_dolo": "ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ.",
            },
        },
        "en": {
            "advice": {
                "adv_diet": "Eat a soft diet, avoid spicy food, and drink plenty of water during the day.",
                "adv_rest": "Rest for three days.",
                "adv_hydration": "Drink plenty of water during the day.",
                "adv_red_flag": "Come immediately if fever goes above 103 or you have trouble breathing.",
                "adv_follow_up": "Come back after three days for follow-up.",
            },
            "instructions": {
                "med_telma": "In the morning, after food.",
                "med_dolo": "After food.",
            },
        },
    },
}

_DEFAULT_WORDING: dict[str, Any] = {"advice": {}, "instructions": {}}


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
    elif "text" in node:
        hint = str(node["text"])
    elif node.get("provisional_diagnosis"):
        hint = str(node["provisional_diagnosis"])
    elif node.get("follow_up"):
        hint = str(node["follow_up"])
    elif node.get("chief_complaint"):
        hint = str(node["chief_complaint"])

    result: dict[str, Any] = {}
    for key, value in node.items():
        if key in {"source_segment_ids", "follow_up_source_segment_ids"}:
            result[key] = _ids_for(hint or "", segments)
        else:
            result[key] = _remap_sources(value, segments, hint)
    return result


def _infer_script_id(payload: dict[str, Any]) -> str | None:
    # Script selection is derived only from the spoken transcript, never from
    # a patient name or record. Demo fixtures are chosen by their content.
    text = " ".join(
        str(segment.get("clean_text") or "") for segment in payload.get("segments", [])
    ).lower()
    if "azithral 500" in text:
        return "hinglish_complete_soap"
    if "telma 40" in text:
        return "kanglish_complete_soap"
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
        fixture_path = _FIXTURES.get(script_id or "")
        if fixture_path is not None and fixture_path.is_file():
            template = json.loads(fixture_path.read_text(encoding="utf-8"))
        else:
            template = _OTHER_SOAPS.get(script_id or "", _EMPTY_SOAP)
        return _remap_sources(copy.deepcopy(template), segments)
