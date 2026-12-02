from __future__ import annotations

import hashlib
import json
import re
import uuid
from pathlib import Path
from typing import Any

import pymupdf
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app.specgraph.corpora_fixtures import ensure_specgraph_corpus_pdf, ensure_specgraph_seed
from app.specgraph.engine import (
    compare_editions,
    ingest_specgraph_corpus_pdf,
    review_change_event,
    run_project_regression_impact,
    serialize_change_row,
)
from app.specgraph.schemas import (
    SGCompareEditionsRequest,
    SGCreateCorpusRequest,
    SGProjectRegressionRequest,
    SGReviewChangeRequest,
)
from app.storage import db, dumps_json, utc_now_iso
from evals.specgraph_benchmark import run_specgraph_evaluation

router = APIRouter(prefix="/api", tags=["specgraph"])


@router.get("/corpora")
def list_corpora() -> list[dict[str, Any]]:
    ensure_specgraph_seed(db)
    rows = db.fetch_all("SELECT * FROM sg_corpora ORDER BY jurisdiction, edition")
    out: list[dict[str, Any]] = []
    for r in rows:
        cnt = db.fetch_one("SELECT COUNT(*) AS n FROM sg_requirements WHERE corpus_id = ?", (r["id"],))
        plates = db.fetch_one("SELECT COUNT(*) AS n FROM sg_standard_plates WHERE corpus_id = ?", (r["id"],))
        out.append(
            {
                "id": r["id"],
                "jurisdiction": r["jurisdiction"],
                "jurisdiction_name": r["jurisdiction_name"],
                "edition": r["edition"],
                "authority_tier": r["authority_tier"],
                "effective_from": r["effective_from"],
                "effective_to": r["effective_to"],
                "source_url": r["source_url"],
                "source_sha256": r["source_sha256"],
                "document_families": json.loads(r["document_families_json"]),
                "seal_disclaimer": r["seal_disclaimer"],
                "pages_processed": r["pages_processed"],
                "requirements_count": int((cnt or {}).get("n", 0)),
                "plates_count": int((plates or {}).get("n", 0)),
            }
        )
    return out


@router.post("/corpora")
def create_corpus(req: SGCreateCorpusRequest) -> dict[str, Any]:
    corpus_id = f"corpus-{req.jurisdiction}-{req.edition}-{uuid.uuid4().hex[:4]}"
    sha = hashlib.sha256(f"{corpus_id}:{req.source_url}".encode("utf-8")).hexdigest()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO sg_corpora
            (id, jurisdiction, jurisdiction_name, edition, authority_tier, effective_from, effective_to, source_url, source_sha256, document_families_json, seal_disclaimer, pages_processed, created_at)
            VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, 'Uploaded reproduction; verify against sealed City Engineer record.', 0, ?)
            """,
            (
                corpus_id,
                req.jurisdiction,
                req.jurisdiction_name,
                req.edition,
                req.authority_tier,
                req.effective_from,
                req.source_url,
                sha,
                dumps_json(req.document_families),
                now,
            ),
        )
    return {"id": corpus_id, "jurisdiction": req.jurisdiction, "edition": req.edition, "source_sha256": sha}


@router.post("/corpora/{corpus_id}/documents")
async def upload_corpus_document(
    corpus_id: str,
    file: UploadFile = File(...),
    title: str = Form("Uploaded Edition Document"),
    document_family: str = Form("standard_specifications"),
) -> dict[str, Any]:
    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF is empty.")
    try:
        return ingest_specgraph_corpus_pdf(
            corpus_id=corpus_id,
            pdf_bytes=pdf_bytes,
            doc_title=title or (file.filename or "Uploaded Specification"),
            doc_family=document_family,
            target_db=db,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/editions/compare")
def trigger_editions_compare(req: SGCompareEditionsRequest) -> dict[str, Any]:
    try:
        return compare_editions(
            jurisdiction=req.jurisdiction,
            from_edition=req.from_edition,
            to_edition=req.to_edition,
            use_scaledown_live=req.use_scaledown_live,
            persist=True,
            target_db=db,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/diffs")
def list_diff_runs() -> list[dict[str, Any]]:
    ensure_specgraph_seed(db)
    rows = db.fetch_all("SELECT * FROM sg_diff_runs ORDER BY created_at DESC LIMIT 20")
    return [
        {
            "run_id": r["id"],
            "jurisdiction": r["jurisdiction"],
            "from_edition": r["from_edition"],
            "to_edition": r["to_edition"],
            "from_hash": r["from_hash"],
            "to_hash": r["to_hash"],
            "status": r["status"],
            "summary": json.loads(r["summary_json"]),
            "cost_telemetry": json.loads(r["cost_telemetry_json"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


@router.get("/diffs/{run_id}")
def get_diff_run(run_id: str) -> dict[str, Any]:
    row = db.fetch_one("SELECT * FROM sg_diff_runs WHERE id = ?", (run_id,))
    if not row:
        raise HTTPException(status_code=404, detail=f"Diff run `{run_id}` not found.")
    changes = [
        serialize_change_row(c)
        for c in db.fetch_all("SELECT * FROM sg_change_events WHERE run_id = ?", (run_id,))
    ]
    return {
        "run_id": row["id"],
        "jurisdiction": row["jurisdiction"],
        "from_edition": row["from_edition"],
        "to_edition": row["to_edition"],
        "from_hash": row["from_hash"],
        "to_hash": row["to_hash"],
        "status": row["status"],
        "summary": json.loads(row["summary_json"]),
        "cost_telemetry": json.loads(row["cost_telemetry_json"]),
        "changes": changes,
        "created_at": row["created_at"],
    }


@router.get("/diffs/{run_id}/changes")
def get_diff_changes(
    run_id: str,
    change_type: str | None = Query(None),
    material_only: bool = Query(False),
) -> list[dict[str, Any]]:
    row = db.fetch_one("SELECT id FROM sg_diff_runs WHERE id = ?", (run_id,))
    if not row:
        raise HTTPException(status_code=404, detail=f"Diff run `{run_id}` not found.")
    sql = "SELECT * FROM sg_change_events WHERE run_id = ?"
    params: list[Any] = [run_id]
    if change_type:
        sql += " AND change_type = ?"
        params.append(change_type)
    if material_only:
        sql += " AND material = 1"
    return [serialize_change_row(r) for r in db.fetch_all(sql, tuple(params))]


@router.post("/changes/{change_id}/review")
def submit_change_review(change_id: str, req: SGReviewChangeRequest) -> dict[str, Any]:
    try:
        return review_change_event(
            change_id=change_id,
            ruling=req.ruling,
            notes=req.notes,
            manual_target_id=req.manual_target_id,
            target_db=db,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/changes/{change_id}/impact")
def get_change_impact(change_id: str) -> dict[str, Any]:
    row = db.fetch_one("SELECT * FROM sg_change_events WHERE id = ?", (change_id,))
    if not row:
        raise HTTPException(status_code=404, detail=f"Change `{change_id}` not found.")
    serialized = serialize_change_row(row)
    return {
        "change_id": change_id,
        "change_type": serialized["change_type"],
        "impact": serialized["impact"],
        "precedence_chain": serialized["precedence_chain"],
    }


@router.post("/projects/{project_id}/regression")
def trigger_project_regression(
    project_id: str,
    req: SGProjectRegressionRequest | None = None,
) -> dict[str, Any]:
    try:
        return run_project_regression_impact(
            project_id=project_id,
            diff_run_id=req.diff_run_id if req else None,
            target_db=db,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/projects/{project_id}/regression/{reg_id}")
def get_project_regression(project_id: str, reg_id: str) -> dict[str, Any]:
    row = db.fetch_one(
        "SELECT payload_json FROM sg_project_regressions WHERE id = ? AND project_id = ?",
        (reg_id, project_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail=f"Regression run `{reg_id}` not found.")
    return json.loads(row["payload_json"])


@router.get("/specgraph/requirements/{req_id:path}/image")
def get_specgraph_requirement_image(req_id: str) -> FileResponse:
    row = db.fetch_one("SELECT corpus_id, image_path FROM sg_requirements WHERE id = ?", (req_id,))
    if not row or not row.get("image_path"):
        raise HTTPException(status_code=404, detail=f"Rendered page image for `{req_id}` not found.")

    img_file = Path(row["image_path"])
    if not img_file.exists():
        pdf_file = ensure_specgraph_corpus_pdf(row["corpus_id"])
        m_idx = re.search(r"_item_(\d+)\.png$", str(img_file))
        if pdf_file and pdf_file.exists() and m_idx:
            page_idx = int(m_idx.group(1)) - 1
            img_file.parent.mkdir(parents=True, exist_ok=True)
            with pymupdf.open(str(pdf_file)) as doc:
                if 0 <= page_idx < len(doc):
                    doc[page_idx].get_pixmap(dpi=126).save(str(img_file))

    if not img_file.exists():
        raise HTTPException(status_code=404, detail=f"Rendered page image for `{req_id}` not found.")
    return FileResponse(str(img_file), media_type="image/png")


@router.get("/specgraph/evals")
def list_specgraph_evals() -> list[dict[str, Any]]:
    rows = db.fetch_all(
        "SELECT id, suite, payload_json, created_at FROM sg_eval_runs ORDER BY created_at DESC LIMIT 10"
    )
    return [json.loads(r["payload_json"]) for r in rows]


@router.post("/specgraph/evals/run")
def trigger_specgraph_eval(suite: str = Query("nebraska_ci_v1")) -> dict[str, Any]:
    res = run_specgraph_evaluation(suite=suite, target_db=db)
    return res.model_dump(mode="json")

