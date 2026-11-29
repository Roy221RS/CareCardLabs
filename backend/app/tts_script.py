"""Build the spoken care-card script from approved care card JSON.

Plan .md section 8, Backend (Member B): fixed order, numbers as the card shows
them, brand names once in Latin form for reliable pronunciation.
"""

from __future__ import annotations

from app.schemas import CareCard


def _latin_brand(name_local: str) -> str:
    """Prefer the Latin brand printed in brackets by the extractor."""
    start, end = name_local.find("("), name_local.find(")")
    if start >= 0 and end > start:
        return name_local[start + 1 : end]
    return name_local


def build_script(card: CareCard) -> str:
    lines: list[str] = []
    if card.greeting:
        lines.append(card.greeting)

    for item in card.medicine_schedule:
        parts = [_latin_brand(item.name_local)]
        times = [
            label
            for active, label in (
                (item.morning, "morning"),
                (item.afternoon, "afternoon"),
                (item.night, "night"),
            )
            if active
        ]
        if times:
            parts.append(", ".join(times))
        if item.food:
            parts.append(f"{item.food} food")
        if item.days is not None:
            parts.append(f"for {item.days} days")
        if item.instruction_local:
            parts.append(item.instruction_local)
        lines.append(": ".join(parts))

    if card.hydration:
        lines.append(card.hydration)
    if card.rest:
        lines.append(card.rest)
    if card.diet:
        lines.append("Diet: " + ", ".join(card.diet))
    for red_flag in card.red_flags:
        lines.append(f"Warning: {red_flag}")
    if card.follow_up:
        lines.append(f"Follow-up: {card.follow_up}")
    return "\n".join(lines)
