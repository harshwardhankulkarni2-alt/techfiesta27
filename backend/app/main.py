from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    admin,
    admin_rollup,
    auth,
    health,
    hod,
    hod_monitoring,
    shared,
    teacher,
    teacher_ai,
    teacher_attainment,
    teacher_workflow,
)
from app.core.config import settings
from app.core.errors import register_exception_handlers


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url=f"{settings.api_v1_prefix}/docs",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url.rstrip("/")],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    app.include_router(health.router, prefix=settings.api_v1_prefix)
    app.include_router(auth.router, prefix=settings.api_v1_prefix)
    app.include_router(shared.router, prefix=settings.api_v1_prefix)
    app.include_router(admin.router, prefix=settings.api_v1_prefix)
    app.include_router(admin_rollup.router, prefix=settings.api_v1_prefix)
    app.include_router(hod.router, prefix=settings.api_v1_prefix)
    app.include_router(hod_monitoring.router, prefix=settings.api_v1_prefix)
    app.include_router(teacher.router, prefix=settings.api_v1_prefix)
    app.include_router(teacher_attainment.router, prefix=settings.api_v1_prefix)
    app.include_router(teacher_ai.router, prefix=settings.api_v1_prefix)
    app.include_router(teacher_workflow.router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
