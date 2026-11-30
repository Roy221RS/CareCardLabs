"""Plain-text care card message for click-to-chat WhatsApp sharing.

DECISION: A owns `frontend/src/lib/whatsapp.ts` (URL building); this module
builds the message body on the backend from the approved care card.
"""

from __future__ import annotations

import re

from app.schemas import CareCard

MAX_CHARS = 1500
APPROVAL_LINE = "Approved by Dr. Demo"


def _latin_brand(name_local: str) -> str:
    match = re.search(r"\(([^)]+)\)", name_local)
    return match.group(1) if match else name_local


def _medicine_line(item) -> str:
    brand = _latin_brand(item.name_local)
    display = item.name_local if "(" in item.name_local else f"{item.name_local} ({brand})"
    icons = " ".join(
        icon
        for active, icon in (
            (item.morning, "☀️"),
            (item.afternoon, "🌤️"),
            (item.night, "🌙"),
        )
        if active
    )
    food = {"after": "after food", "before": "before food"}.get(
        item.food or "", item.food
    )
    pieces = [display]
    if icons:
        pieces.append(icons)
    if food:
        pieces.append(food)
    if item.days is not None:
        pieces.append(f"for {item.days} days")
    return ": ".join(pieces[:2]) + (" — " + " — ".join(pieces[2:]) if len(pieces) > 2 else "")


def _truncate(lines: list[str], protected: set[str]) -> list[str]:
    message = "\n".join(lines)
    if len(message) <= MAX_CHARS:
        return lines
    # Shorten diet/advice lines first; never touch medicines or red flags.
    lines = [line for line in lines if not line.startswith("Diet:")]
    message = "\n".join(lines)
    if len(message) <= MAX_CHARS:
        return lines
    for index, line in enumerate(lines):
        if len(message) <= MAX_CHARS:
            break
        if line in protected or len(line) <= 40:
            continue
        lines[index] = line[:37].rstrip() + "…"
        message = "\n".join(lines)
    return lines


def build_message(card: CareCard) -> str:
    lines: list[str] = []
    protected: set[str] = set()

    if card.greeting:
        lines.append(card.greeting)
    for item in card.medicine_schedule:
        line = _medicine_line(item)
        protected.add(line)
        lines.append(line)
    if card.hydration:
        lines.append(f"💧 {card.hydration}")
    if card.rest:
        lines.append(f"🛌 {card.rest}")
    if card.diet:
        lines.append("Diet: " + ", ".join(card.diet))
    for red_flag in card.red_flags:
        line = f"⚠️ {red_flag}"
        protected.add(line)
        lines.append(line)
    if card.follow_up:
        lines.append(f"Follow-up: {card.follow_up}")
    lines.append(APPROVAL_LINE)
    protected.add(APPROVAL_LINE)

    return "\n".join(_truncate(lines, protected))
