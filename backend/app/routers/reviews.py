from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import EngineerFeedbackRequest
from app.storage import db, dumps_json, utc_now_iso

router = APIRouter(prefix="/api/reviews", tags=["reviews"])


def _get_review_or_404(review_id: str) -> dict[str, Any]:
    row = db.fetch_one("SELECT * FROM reviews WHERE id = ?", (review_id,))
    if not row:
        raise HTTPException(status_code=404, detail=f"Review `{review_id}` not found.")
    return row


@router.get("")
def list_reviews(project_id: str | None = Query(None)) -> list[dict[str, Any]]:
    if project_id:
        rows = db.fetch_all(
            "SELECT * FROM reviews WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        )
    else:
        rows = db.fetch_all("SELECT * FROM reviews ORDER BY created_at DESC LIMIT 25")
    return [
        {
            "review_id": r["id"],
            "project_id": r["project_id"],
            "pipeline_mode": r["pipeline_mode"],
            "manifest": json.loads(r["manifest_json"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


@router.get("/{review_id}")
def get_review(review_id: str) -> dict[str, Any]:
    row = _get_review_or_404(review_id)
    manifest = json.loads(row["manifest_json"])
    f_rows = db.fetch_all(
        "SELECT payload_json FROM findings WHERE review_id = ?",
        (review_id,),
    )
    findings = [json.loads(f["payload_json"]) for f in f_rows]
    return {
        "review_id": review_id,
        "project_id": row["project_id"],
        "pipeline_mode": row["pipeline_mode"],
        "manifest": manifest,
        "findings": findings,
    }


@router.get("/{review_id}/requirements")
def get_review_requirements(review_id: str) -> list[dict[str, Any]]:
    row = _get_review_or_404(review_id)
    manifest = json.loads(row["manifest_json"])
    req_rows = db.fetch_all(
        """
        SELECT payload_json FROM requirement_versions
        WHERE jurisdiction_id = ? AND source_version = ?
        ORDER BY requirement_id
        """,
        (manifest["jurisdiction_id"], manifest["jurisdiction_version"]),
    )
    return [json.loads(r["payload_json"]) for r in req_rows]


@router.get("/{review_id}/findings")
def get_review_findings(
    review_id: str,
    verdict: str | None = Query(None),
) -> list[dict[str, Any]]:
    _get_review_or_404(review_id)
    if verdict:
        rows = db.fetch_all(
            "SELECT payload_json FROM findings WHERE review_id = ? AND verdict = ?",
            (review_id, verdict),
        )
    else:
        rows = db.fetch_all(
            "SELECT payload_json FROM findings WHERE review_id = ?",
            (review_id,),
        )
    return [json.loads(r["payload_json"]) for r in rows]


@router.get("/{review_id}/coverage")
def get_review_coverage(review_id: str) -> dict[str, Any]:
    row = _get_review_or_404(review_id)
    manifest = json.loads(row["manifest_json"])
    f_rows = db.fetch_all(
        "SELECT requirement_id, verdict FROM findings WHERE review_id = ?",
        (review_id,),
    )
    by_discipline: dict[str, dict[str, int]] = {}
    full_findings = db.fetch_all("SELECT payload_json FROM findings WHERE review_id = ?", (review_id,))
    for fr in full_findings:
        p = json.loads(fr["payload_json"])
        d = p["discipline"]
        by_discipline.setdefault(d, {"pass": 0, "fail": 0, "insufficient": 0, "na": 0, "error": 0})
        if p["verdict"] == "SUPPORTED_PASS":
            by_discipline[d]["pass"] += 1
        elif p["verdict"] == "SUPPORTED_FAIL":
            by_discipline[d]["fail"] += 1
        elif p["verdict"] == "INSUFFICIENT_EVIDENCE":
            by_discipline[d]["insufficient"] += 1
        elif p["verdict"] == "NOT_APPLICABLE":
            by_discipline[d]["na"] += 1
        else:
            by_discipline[d]["error"] += 1

    return {
        "manifest": manifest,
        "resolved_requirement_count": len(f_rows),
        "coverage_assertion_passed": manifest["silent_skips"] == 0,
        "by_discipline": by_discipline,
    }


@router.get("/{review_id}/trace")
def get_review_trace(
    review_id: str,
    requirement_id: str | None = Query(None),
) -> dict[str, Any]:
    _get_review_or_404(review_id)
    if requirement_id:
        row = db.fetch_one(
            "SELECT requirement_id, trace_json FROM findings WHERE review_id = ? AND requirement_id = ?",
            (review_id, requirement_id),
        )
        if not row:
            raise HTTPException(status_code=404, detail=f"Trace for `{requirement_id}` not found.")
        return {row["requirement_id"]: json.loads(row["trace_json"])}

    rows = db.fetch_all(
        "SELECT requirement_id, trace_json FROM findings WHERE review_id = ?",
        (review_id,),
    )
    return {r["requirement_id"]: json.loads(r["trace_json"]) for r in rows}


@router.post("/{review_id}/findings/{finding_id}/feedback")
def record_engineer_feedback(
    review_id: str,
    finding_id: str,
    req: EngineerFeedbackRequest,
) -> dict[str, Any]:
    """
    Review-Learning Loop (Page 19):
    Captures engineer acceptance or disagreement, updates the finding state, and promotes
    disagreements into persistent regression `eval_cases` so future model/prompt changes are tested.
    """
    _get_review_or_404(review_id)
    f_row = db.fetch_one(
        "SELECT id, requirement_id, payload_json FROM findings WHERE id = ? AND review_id = ?",
        (finding_id, review_id),
    )
    if not f_row:
        raise HTTPException(status_code=404, detail=f"Finding `{finding_id}` not found.")

    payload = json.loads(f_row["payload_json"])
    payload["engineer_decision"] = req.decision
    payload["engineer_note"] = req.reason

    fb_id = f"fb-{uuid.uuid4().hex[:8]}"
    now = utc_now_iso()
    promoted = req.decision in ("OVERRIDDEN_PASS", "OVERRIDDEN_FAIL")

    with db.session() as conn:
        conn.execute(
            "UPDATE findings SET payload_json = ? WHERE id = ?",
            (dumps_json(payload), finding_id),
        )
        conn.execute(
            """
            INSERT INTO reviewer_feedback
            (id, review_id, finding_id, requirement_id, decision, reason, failure_category, promoted_to_eval_case, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fb_id,
                review_id,
                finding_id,
                f_row["requirement_id"],
                req.decision,
                req.reason,
                req.failure_category,
                1 if promoted else 0,
                now,
            ),
        )
        if promoted:
            eval_case_id = f"REG-{uuid.uuid4().hex[:6].upper()}"
            conn.execute(
                """
                INSERT INTO eval_cases (id, suite, mutation_family, payload_json, created_at)
                VALUES (?, 'engineer_regression_v1', ?, ?, ?)
                """,
                (
                    eval_case_id,
                    req.failure_category,
                    dumps_json(
                        {
                            "review_id": review_id,
                            "finding_id": finding_id,
                            "requirement_id": f_row["requirement_id"],
                            "system_verdict": payload["verdict"],
                            "engineer_decision": req.decision,
                            "reason": req.reason,
                        }
                    ),
                    now,
                ),
            )

    return {
        "feedback_id": fb_id,
        "finding": payload,
        "promoted_to_regression_suite": promoted,
    }
