"""SQLModel engine and session for the SQLite database at backend/data/app.db."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import inspect, text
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
    """Create tables and add columns introduced after the first demo build.

    DECISION: models.py lands in Phase 1; importing it there registers the
    tables in SQLModel.metadata before this call runs. SQLite does not alter
    existing tables through ``create_all``, so the demo-record marker is
    added explicitly for databases created by earlier builds.
    """
    SQLModel.metadata.create_all(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("patient")}
    if "is_demo" not in columns:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE patient ADD COLUMN is_demo BOOLEAN NOT NULL DEFAULT 1")
            )


def get_session():
    with SessionLocal() as session:
        yield session
