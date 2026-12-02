from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from app.pipeline.compiler import compile_jurisdiction_documents, compute_version_diff
from app.pipeline.ingestion import ingest_uploaded_pdf
from app.storage import db

router = APIRouter(prefix="/api/jurisdictions", tags=["jurisdictions"])


@router.get("")
def list_jurisdictions() -> list[dict[str, Any]]:
    rows = db.fetch_all("SELECT * FROM jurisdictions ORDER BY name")
    result: list[dict[str, Any]] = []
    for r in rows:
        docs = db.fetch_all(
            "SELECT id, title, doc_type, version, is_current, page_count, created_at FROM jurisdiction_documents WHERE jurisdiction_id = ? ORDER BY version DESC, title",
            (r["id"],),
        )
        req_count = db.fetch_one(
            "SELECT COUNT(*) AS n FROM requirement_versions WHERE jurisdiction_id = ? AND source_version = ?",
            (r["id"], r["current_version"]),
        )
        result.append(
            {
                "id": r["id"],
                "name": r["name"],
                "state": r["state"],
                "current_version": r["current_version"],
                "available_versions": json.loads(r["available_versions_json"]),
                "description": r["description"],
                "active_requirements_count": int((req_count or {}).get("n", 0)),
                "documents": docs,
            }
        )
    return result


@router.post("/{jurisdiction_id}/documents")
async def upload_jurisdiction_document(
    jurisdiction_id: str,
    file: UploadFile = File(...),
    title: str = Form("Uploaded Governing Specification"),
    doc_type: str = Form("standard_specification"),
    version: str = Form("2024"),
) -> dict[str, Any]:
    jur = db.fetch_one("SELECT id FROM jurisdictions WHERE id = ?", (jurisdiction_id,))
    if not jur:
        raise HTTPException(status_code=404, detail=f"Jurisdiction `{jurisdiction_id}` not found.")

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")

    doc_id = f"jdoc-{uuid.uuid4().hex[:8]}"
    return ingest_uploaded_pdf(
        target_db=db,
        owner_kind="jurisdiction",
        owner_id=jurisdiction_id,
        doc_id=doc_id,
        title=title or (file.filename or "Uploaded Specification"),
        doc_category=doc_type,
        pdf_bytes=pdf_bytes,
        version=version,
    )


@router.post("/{jurisdiction_id}/compile")
def compile_jurisdiction(
    jurisdiction_id: str,
    version: str = Query("2024"),
) -> dict[str, Any]:
    jur = db.fetch_one("SELECT id FROM jurisdictions WHERE id = ?", (jurisdiction_id,))
    if not jur:
        raise HTTPException(status_code=404, detail=f"Jurisdiction `{jurisdiction_id}` not found.")
    return compile_jurisdiction_documents(jurisdiction_id=jurisdiction_id, version=version)


@router.get("/{jurisdiction_id}/requirements")
def get_jurisdiction_requirements(
    jurisdiction_id: str,
    version: str = Query("2024"),
    discipline: str | None = Query(None),
    rule_type: str | None = Query(None),
) -> list[dict[str, Any]]:
    sql = "SELECT payload_json FROM requirement_versions WHERE jurisdiction_id = ? AND source_version = ?"
    params: list[Any] = [jurisdiction_id, version]
    if discipline:
        sql += " AND discipline = ?"
        params.append(discipline)
    if rule_type:
        sql += " AND rule_type = ?"
        params.append(rule_type)
    sql += " ORDER BY requirement_id"
    rows = db.fetch_all(sql, tuple(params))
    return [json.loads(r["payload_json"]) for r in rows]


@router.get("/{jurisdiction_id}/version-diff")
def get_jurisdiction_version_diff(
    jurisdiction_id: str,
    from_version: str = Query("2019"),
    to_version: str = Query("2024"),
) -> dict[str, Any]:
    return compute_version_diff(
        jurisdiction_id=jurisdiction_id,
        from_version=from_version,
        to_version=to_version,
    )
