from __future__ import annotations

import json
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Literal

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import BACKEND_ROOT, settings as runtime_settings
from app.pipeline.engine import run_project_review
from app.pipeline.ingestion import ensure_seed_data
from app.routers import documents, evals, jurisdictions, projects, reviews, settings, specgraph
from app.specgraph.corpora_fixtures import ensure_specgraph_seed
from app.specgraph.engine import compare_editions
from app.storage import db, dumps_json, utc_now_iso
from evals.benchmark import run_evaluation_suite
from evals.specgraph_benchmark import run_specgraph_evaluation

APP_VERSION = "0.1.0"
_BOOTSTRAP_LOCK = threading.RLock()
_WORKSPACE_BOOTSTRAPPED = False


def _seed_precomputed_eval_runs() -> None:
    """
    Loads committed benchmark JSON artifacts (`results/omaha_demo_v1/metrics.json` and
    `results/nebraska_ci_v1/specgraph_metrics.json`) in ~2ms on cold start so serverless
    functions avoid recomputing 4x50 + 6x80 baselines during startup.
    Falls back to live computation if precomputed JSON files are absent.
    """
    if not db.fetch_one("SELECT id FROM eval_runs LIMIT 1"):
        bundled_ec = BACKEND_ROOT / "results" / "omaha_demo_v1" / "metrics.json"
        if bundled_ec.exists():
            payload = json.loads(bundled_ec.read_text(encoding="utf-8"))
            eval_id = "eval-seed-omaha-demo-v1"
            payload["eval_id"] = eval_id
            with db.session() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO eval_runs (id, suite, payload_json, created_at) VALUES (?, ?, ?, ?)",
                    (eval_id, "omaha_demo_v1", dumps_json(payload), utc_now_iso()),
                )
        else:
            run_evaluation_suite(suite="omaha_demo_v1")

    if not db.fetch_one("SELECT id FROM sg_eval_runs LIMIT 1"):
        bundled_sg = BACKEND_ROOT / "results" / "nebraska_ci_v1" / "specgraph_metrics.json"
        if bundled_sg.exists():
            payload_sg = json.loads(bundled_sg.read_text(encoding="utf-8"))
            sg_eval_id = "sgeval_seed_nebraska_ci_v1"
            payload_sg["eval_id"] = sg_eval_id
            with db.session() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO sg_eval_runs (id, suite, payload_json, created_at) VALUES (?, ?, ?, ?)",
                    (sg_eval_id, "nebraska_ci_v1", dumps_json(payload_sg), utc_now_iso()),
                )
        else:
            run_specgraph_evaluation(suite="nebraska_ci_v1", target_db=db)


def bootstrap_workspace_state() -> None:
    """
    Idempotently seeds the City of Omaha 2024/2019 corpus, synthetic plan packages,
    deterministic initial reviews, SpecGraph Nebraska corpora & diffs, and benchmark runs.
    Uses lazy on-demand PNG rendering so serverless cold starts complete in < 800ms.
    """
    global _WORKSPACE_BOOTSTRAPPED
    if _WORKSPACE_BOOTSTRAPPED and db.db_path.exists():
        return

    with _BOOTSTRAP_LOCK:
        if _WORKSPACE_BOOTSTRAPPED and db.db_path.exists():
            return

        runtime_settings.ensure_runtime_dirs()
        db._init_schema()

        ensure_seed_data(db, render_pngs=False)
        if not db.fetch_one("SELECT id FROM reviews LIMIT 1"):
            run_project_review(
                "proj-omaha-compliant",
                persist=True,
                use_scaledown_live=False,
                fixed_review_id="rev-seed-omaha-compliant",
            )
            run_project_review(
                "proj-omaha-mutated",
                persist=True,
                use_scaledown_live=False,
                fixed_review_id="rev-seed-omaha-mutated",
            )

        ensure_specgraph_seed(db, render_pngs=False)
        if not db.fetch_one("SELECT id FROM sg_diff_runs LIMIT 1"):
            compare_editions(
                "omaha-ne",
                "2020",
                "2024",
                use_scaledown_live=False,
                persist=True,
                target_db=db,
                fixed_run_id="diff_seed_omaha_2020_2024",
            )
            compare_editions(
                "lincoln-ne",
                "2020",
                "2026",
                use_scaledown_live=False,
                persist=True,
                target_db=db,
                fixed_run_id="diff_seed_lincoln_2020_2026",
            )

        _seed_precomputed_eval_runs()
        _WORKSPACE_BOOTSTRAPPED = True


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not runtime_settings.is_serverless:
        bootstrap_workspace_state()
    yield


app = FastAPI(
    title="EvidenceComplete & SpecGraph CI — Municipal Review Reliability Engine",
    description=(
        "Version-aware, multimodal requirement-coverage and standards-drift engine "
        "that compiles municipal standards into atomic rules, proves zero silent skips, "
        "and detects cross-edition plate and specification regressions."
    ),
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=runtime_settings.cors_origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def ensure_serverless_seed_middleware(request: Request, call_next: Any) -> Response:
    if request.url.path.startswith("/api"):
        bootstrap_workspace_state()
    return await call_next(request)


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
    serverless: bool
    scaledown_configured: bool
    timestamp: datetime


@app.get("/", response_model=HealthResponse, tags=["health"])
async def root_status() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="cityverse-backend",
        version=APP_VERSION,
        serverless=runtime_settings.is_serverless,
        scaledown_configured=runtime_settings.has_scaledown_key,
        timestamp=datetime.now(timezone.utc),
    )


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="cityverse-backend",
        version=APP_VERSION,
        serverless=runtime_settings.is_serverless,
        scaledown_configured=runtime_settings.has_scaledown_key,
        timestamp=datetime.now(timezone.utc),
    )
