"""API router registry."""

from fastapi import APIRouter

from app.routers import consultations, demo, patients

api_router = APIRouter()
api_router.include_router(patients.router, prefix="/patients", tags=["patients"])
api_router.include_router(consultations.router, tags=["consultations"])
api_router.include_router(consultations.segments_router, prefix="/segments", tags=["segments"])
api_router.include_router(demo.router, prefix="/demo", tags=["demo"])
