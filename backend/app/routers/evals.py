from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas import EvalRunResponse, RunEvalRequest
from app.storage import db
from evals.benchmark import run_evaluation_suite

router = APIRouter(prefix="/api/evals", tags=["evals"])


@router.get("")
def list_eval_runs() -> list[dict[str, Any]]:
    rows = db.fetch_all("SELECT id, suite, payload_json, created_at FROM eval_runs ORDER BY created_at DESC LIMIT 20")
    out: list[dict[str, Any]] = []
    for r in rows:
        payload = json.loads(r["payload_json"])
        out.append(
            {
                "eval_id": r["id"],
                "suite": r["suite"],
                "created_at": r["created_at"],
                "target_checks": payload.get("target_checks", {}),
                "baselines": payload.get("baselines", []),
            }
        )
    return out


@router.post("/run", response_model=EvalRunResponse)
def trigger_eval_run(req: RunEvalRequest | None = None) -> EvalRunResponse:
    cfg = req or RunEvalRequest()
    return run_evaluation_suite(suite=cfg.suite, baselines=cfg.baselines)


@router.get("/{eval_id}")
def get_eval_run(eval_id: str) -> dict[str, Any]:
    row = db.fetch_one("SELECT payload_json FROM eval_runs WHERE id = ?", (eval_id,))
    if not row:
        raise HTTPException(status_code=404, detail=f"Eval run `{eval_id}` not found.")
    return json.loads(row["payload_json"])
