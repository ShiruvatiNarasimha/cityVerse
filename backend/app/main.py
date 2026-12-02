from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncIterator, Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import settings as runtime_settings
from app.pipeline.engine import run_project_review
from app.pipeline.ingestion import ensure_seed_data
from app.routers import documents, evals, jurisdictions, projects, reviews, settings, specgraph
from app.specgraph.corpora_fixtures import ensure_specgraph_seed
from app.specgraph.engine import compare_editions
from app.storage import db
from evals.benchmark import run_evaluation_suite
from evals.specgraph_benchmark import run_specgraph_evaluation

APP_VERSION = "0.1.0"


def bootstrap_workspace_state() -> None:
    """
    Seeds the City of Omaha 2024/2019 corpus, synthetic plan packages, initial reviews,
    and an initial benchmark run so the UI immediately loads auditable findings & traces.
    """
    ensure_seed_data(db)
    existing_rev = db.fetch_one("SELECT id FROM reviews LIMIT 1")
    if not existing_rev:
        run_project_review("proj-omaha-compliant", persist=True, use_scaledown_live=False)
        run_project_review("proj-omaha-mutated", persist=True, use_scaledown_live=False)

    existing_eval = db.fetch_one("SELECT id FROM eval_runs LIMIT 1")
    if not existing_eval:
        run_evaluation_suite(suite="omaha_demo_v1")

    # Bootstrap SpecGraph Regression Lab (Omaha 2020->2024 + Lincoln 2020->2026 + 80-pair benchmark)
    db._init_schema()
    ensure_specgraph_seed(db)
    if not db.fetch_one("SELECT id FROM sg_diff_runs LIMIT 1"):
        compare_editions("omaha-ne", "2020", "2024", use_scaledown_live=False, persist=True, target_db=db)
        compare_editions("lincoln-ne", "2020", "2026", use_scaledown_live=False, persist=True, target_db=db)
    if not db.fetch_one("SELECT id FROM sg_eval_runs LIMIT 1"):
        run_specgraph_evaluation(suite="nebraska_ci_v1", target_db=db)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    bootstrap_workspace_state()
    yield


app = FastAPI(
    title="EvidenceComplete — Municipal Review Reliability Engine",
    description=(
        "Version-aware, multimodal requirement-coverage engine that compiles municipal standards "
        "into atomic rules, retrieves text + drawing evidence, enforces calibrated abstention, "
        "and proves zero silent skips."
    ),
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=runtime_settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(jurisdictions.router)
app.include_router(projects.router)
app.include_router(reviews.router)
app.include_router(evals.router)
app.include_router(documents.router)
app.include_router(settings.router)
app.include_router(specgraph.router)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    timestamp: datetime


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="cityverse-backend",
        version=APP_VERSION,
        timestamp=datetime.now(timezone.utc),
    )
