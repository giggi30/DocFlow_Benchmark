from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db.database import init_db
from app.routers import models, runs


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    settings = get_settings()
    settings.resolved_upload_dir.mkdir(parents=True, exist_ok=True)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="DocFlow Benchmark Suite API",
        version="0.1.0",
        description="Fase 1 — Scaffolding FastAPI, SQLite e Telemetria OpenRouter (/decisions, /chat/completions, /generation).",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(models.router)
    app.include_router(runs.router)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "phase": "phase_1"}

    return app


app = create_app()
