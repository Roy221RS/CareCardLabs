"""Demo script catalogue (scripts themselves are owned by Member C)."""

from __future__ import annotations

from fastapi import APIRouter

from app.demo_scripts import list_scripts
from app.schemas import DemoScript

router = APIRouter()


@router.get("/scripts", response_model=list[DemoScript])
def get_scripts() -> list[dict]:
    return list_scripts()
