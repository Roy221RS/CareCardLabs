"""SQLModel engine and session for the SQLite database at backend/data/app.db."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy.orm import sessionmaker
from sqlmodel import Session, SQLModel, create_engine

from app import models  # noqa: F401  # registers tables in SQLModel.metadata

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "app.db"
DB_PATH = Path(os.environ.get("CARECARD_DB_PATH", DEFAULT_DB_PATH))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(
    bind=engine, class_=Session, expire_on_commit=False, autoflush=False
)


def create_db_and_tables() -> None:
    """Create all registered SQLModel tables at startup.

    DECISION: models.py lands in Phase 1; importing it there registers the
    tables in SQLModel.metadata before this call runs.
    """
    SQLModel.metadata.create_all(engine)


def get_session():
    with SessionLocal() as session:
        yield session
