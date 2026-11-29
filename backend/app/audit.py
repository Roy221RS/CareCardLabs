"""Audit log helper — every edit/resolution/approval is recorded."""

from __future__ import annotations

from typing import Any

from sqlmodel import Session

from app.models import AuditLog


def log_action(
    session: Session,
    consultation_id: int,
    action: str,
    *,
    actor: str = "Dr. Demo",
    field_path: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditLog(
            consultation_id=consultation_id,
            actor=actor,
            action=action,
            field_path=field_path,
            before=before,
            after=after,
        )
    )
