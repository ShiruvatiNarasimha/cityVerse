from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.pipeline.engine import run_project_review
from app.pipeline.ingestion import ingest_uploaded_pdf
from app.schemas import CreateProjectRequest, RunReviewRequest
from app.storage import db, utc_now_iso

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _serialize_project(row: dict[str, Any]) -> dict[str, Any]:
    docs = db.fetch_all(
        """
        SELECT id, project_id, title, doc_category, sheet_code, revision, page_count, created_at
        FROM project_documents
        WHERE project_id = ?
        ORDER BY created_at, id
        """,
        (row["id"],),
    )
    latest_rev = db.fetch_one(
        "SELECT id, pipeline_mode, manifest_json, created_at FROM reviews WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
        (row["id"],),
    )
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "jurisdiction_id": row["jurisdiction_id"],
        "target_spec_version": row["target_spec_version"],
        "review_stage": row["review_stage"],
        "discipline": row["discipline"],
        "road_class": row["road_class"],
        "design_speed_mph": row["design_speed_mph"],
        "has_ada_ramps": bool(row["has_ada_ramps"]),
        "has_storm_drainage": bool(row["has_storm_drainage"]),
        "variant_label": row["variant_label"],
        "injected_mutations": json.loads(row["injected_mutations_json"] or "[]"),
        "created_at": row["created_at"],
        "documents": docs,
        "latest_review": json.loads(latest_rev["manifest_json"]) if latest_rev else None,
    }


@router.get("")
def list_projects() -> list[dict[str, Any]]:
    rows = db.fetch_all("SELECT * FROM project_records ORDER BY id DESC")
    return [_serialize_project(r) for r in rows]


@router.post("")
def create_project(req: CreateProjectRequest) -> dict[str, Any]:
    proj_id = f"proj-{uuid.uuid4().hex[:8]}"
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO project_records
            (id, name, description, jurisdiction_id, target_spec_version, review_stage, discipline, road_class, design_speed_mph, has_ada_ramps, has_storm_drainage, variant_label, injected_mutations_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'custom', '[]', ?)
            """,
            (
                proj_id,
                req.name,
                req.description,
                req.jurisdiction_id,
                req.target_spec_version,
                req.review_stage,
                req.discipline,
                req.road_class,
                req.design_speed_mph,
                1 if req.has_ada_ramps else 0,
                1 if req.has_storm_drainage else 0,
                now,
            ),
        )
    row = db.fetch_one("SELECT * FROM project_records WHERE id = ?", (proj_id,))
    assert row is not None
    return _serialize_project(row)


@router.get("/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    row = db.fetch_one("SELECT * FROM project_records WHERE id = ?", (project_id,))
    if not row:
        raise HTTPException(status_code=404, detail=f"Project `{project_id}` not found.")
    return _serialize_project(row)


@router.post("/{project_id}/documents")
async def upload_project_document(
    project_id: str,
    file: UploadFile = File(...),
    title: str = Form("Uploaded Submittal Plan / Report"),
    doc_category: str = Form("plan_set"),
) -> dict[str, Any]:
    proj = db.fetch_one("SELECT id FROM project_records WHERE id = ?", (project_id,))
    if not proj:
        raise HTTPException(status_code=404, detail=f"Project `{project_id}` not found.")

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")

    doc_id = f"{project_id}-doc-{uuid.uuid4().hex[:6]}"
    return ingest_uploaded_pdf(
        target_db=db,
        owner_kind="project",
        owner_id=project_id,
        doc_id=doc_id,
        title=title or (file.filename or "Uploaded Submittal"),
        doc_category=doc_category,
        pdf_bytes=pdf_bytes,
    )


@router.post("/{project_id}/review")
def trigger_project_review(
    project_id: str,
    req: RunReviewRequest | None = None,
) -> dict[str, Any]:
    proj = db.fetch_one("SELECT id FROM project_records WHERE id = ?", (project_id,))
    if not proj:
        raise HTTPException(status_code=404, detail=f"Project `{project_id}` not found.")

    cfg = req or RunReviewRequest()
    result = run_project_review(
        project_id=project_id,
        jurisdiction_version=cfg.jurisdiction_version,
        review_stage=cfg.review_stage,
        discipline=cfg.discipline,
        pipeline_mode=cfg.pipeline_mode,
        simulate_fault_on_requirement_id=cfg.simulate_fault_on_requirement_id,
        use_scaledown_live=cfg.use_scaledown_live,
        persist=True,
    )
    return {
        "review_id": result["manifest"].review_id,
        "manifest": result["manifest"],
        "findings": result["findings"],
    }
