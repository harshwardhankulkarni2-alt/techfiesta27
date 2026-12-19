from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import settings
from app.core.db import check_database

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    ai_mode: str
    database: str
    timestamp: str


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    db_ok = check_database()
    return HealthResponse(
        status="ok",
        service="poorna-backend",
        version=settings.app_version,
        environment=settings.app_env,
        ai_mode=settings.ai_mode,
        database="connected" if db_ok else "unreachable",
        timestamp=datetime.now(UTC).isoformat(),
    )
