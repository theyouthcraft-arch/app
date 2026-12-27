"""FastAPI entrypoint for the YouthCraft Health Platform (Milestone 1)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.routers import auth, core, journey, lab_reports, wearables
from app.seed import ensure_seed_personas
from app.worker import BackgroundWorker

worker = BackgroundWorker()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    s = get_settings()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_seed_personas(db)
    finally:
        db.close()
    if s.run_worker_in_process:
        worker.start()
    try:
        yield
    finally:
        worker.stop()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="YouthCraft Health Platform API",
        version="1.0.0",
        description="Milestone 1: Accounts, PDF Blood Report Parsing, Review Queue & Formally Verified Youth Score.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth.router)
    app.include_router(lab_reports.router)
    app.include_router(wearables.router)
    app.include_router(core.router)
    app.include_router(journey.router)

    @app.get("/healthz")
    def healthz() -> dict:
        return {
            "ok": True,
            "env": s.env,
            "lean_core_available": s.lean_core_bin.exists(),
        }

    return app


app = create_app()
