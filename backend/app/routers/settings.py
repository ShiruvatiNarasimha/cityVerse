from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.config import BACKEND_ROOT, settings
from app.llm.scaledown import scaledown_client
from app.schemas import ScaleDownConfigUpdate
from app.storage import db

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/scaledown")
def get_scaledown_status() -> dict[str, Any]:
    reg_cases = db.fetch_one("SELECT COUNT(*) AS n FROM eval_cases")
    feedback_count = db.fetch_one("SELECT COUNT(*) AS n FROM reviewer_feedback")
    return {
        "configured": settings.has_scaledown_key,
        "masked_key": settings.masked_scaledown_key,
        "api_url": settings.scaledown_api_url,
        "supported_endpoints": [
            "POST /compress/raw/ (Intent-preserving context compression)",
            "POST /classify (Rubric classification with calibrated softmax probabilities)",
            "POST /v1/chat/completions [model=extract] (Schema-driven entity extraction)",
            "POST /v1/chat/completions [model=summarize] (Abstractive engineering summarization)",
            "POST /v1/scaledown (Structured rubric decisions)",
        ],
        "regression_cases_captured": int((reg_cases or {}).get("n", 0)),
        "engineer_feedback_count": int((feedback_count or {}).get("n", 0)),
    }


@router.post("/scaledown")
def update_scaledown_config(req: ScaleDownConfigUpdate) -> dict[str, Any]:
    settings.scaledown_api_key = req.api_key.strip()
    settings.scaledown_api_url = req.api_url.strip().rstrip("/")

    # Persist into backend/.env locally when running on a writable dev filesystem
    if not settings.is_serverless:
        try:
            env_path = BACKEND_ROOT / ".env"
            lines: list[str] = []
            if env_path.exists():
                for ln in env_path.read_text(encoding="utf-8").splitlines():
                    if not ln.startswith(("SCALEDOWN_API_KEY=", "SCALEDOWN_API_URL=")):
                        lines.append(ln)
            lines.append(f"SCALEDOWN_API_KEY={settings.scaledown_api_key}")
            lines.append(f"SCALEDOWN_API_URL={settings.scaledown_api_url}")
            env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            pass

    probe = scaledown_client.test_live_connection()
    return {
        "configured": settings.has_scaledown_key,
        "masked_key": settings.masked_scaledown_key,
        "api_url": settings.scaledown_api_url,
        "probe": probe,
    }


@router.post("/scaledown/test")
def probe_scaledown_connection() -> dict[str, Any]:
    return scaledown_client.test_live_connection()
