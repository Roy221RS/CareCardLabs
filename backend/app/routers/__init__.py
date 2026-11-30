"""API router registry."""

from fastapi import APIRouter

from app.routers import (
    audio,
    consultations,
    dashboard,
    demo,
    drugs,
    notes,
    patients,
)

api_router = APIRouter()
api_router.include_router(patients.router, prefix="/patients", tags=["patients"])
api_router.include_router(dashboard.router, tags=["dashboard"])
api_router.include_router(consultations.router, tags=["consultations"])
api_router.include_router(consultations.segments_router, prefix="/segments", tags=["segments"])
api_router.include_router(demo.router, prefix="/demo", tags=["demo"])
api_router.include_router(notes.router, tags=["notes"])
api_router.include_router(audio.router, tags=["audio"])
api_router.include_router(drugs.router, tags=["drugs"])
