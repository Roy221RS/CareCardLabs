"""Tag extraction from transcript segments using the demo drug dictionary."""

from __future__ import annotations

import re
from typing import Any

from app.pipeline.drug_matcher import get_drugs, normalize


def medicine_tags(text: str, segment_id: int) -> list[dict[str, Any]]:
    normalized = normalize(text)
    tags: list[dict[str, Any]] = []
    seen: set[str] = set()
    for drug in get_drugs():
        for alias in [drug["brand"], *drug["aliases"]]:
            alias_norm = normalize(alias)
            if alias_norm and re.search(rf"\b{re.escape(alias_norm)}\b", normalized):
                if drug["brand"] not in seen:
                    tags.append(
                        {
                            "kind": "medicine",
                            "value": drug["brand"],
                            "segment_id": segment_id,
                        }
                    )
                    seen.add(drug["brand"])
                break
    return tags
