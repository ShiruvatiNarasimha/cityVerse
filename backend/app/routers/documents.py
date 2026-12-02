from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.storage import db

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("/{doc_id}/pages")
def list_document_pages(doc_id: str) -> list[dict[str, Any]]:
    rows = db.fetch_all(
        """
        SELECT id, owner_kind, document_id, page_number, sheet_code, sheet_title, visual_summary, width, height
        FROM document_pages
        WHERE document_id = ?
        ORDER BY page_number
        """,
        (doc_id,),
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"Document `{doc_id}` pages not found.")
    return rows


@router.get("/{doc_id}/pdf")
def download_document_pdf(doc_id: str) -> FileResponse:
    p_row = db.fetch_one("SELECT pdf_path, title FROM project_documents WHERE id = ?", (doc_id,))
    j_row = db.fetch_one("SELECT pdf_path, title FROM jurisdiction_documents WHERE id = ?", (doc_id,))
    row = p_row or j_row
    if not row or not row.get("pdf_path") or not Path(row["pdf_path"]).exists():
        raise HTTPException(status_code=404, detail=f"PDF file for `{doc_id}` not found.")
    return FileResponse(
        row["pdf_path"],
        media_type="application/pdf",
        filename=f"{doc_id}.pdf",
    )


@router.get("/{doc_id}/pages/{page_number}/image")
def get_document_page_image(doc_id: str, page_number: int) -> FileResponse:
    row = db.fetch_one(
        "SELECT image_path FROM document_pages WHERE document_id = ? AND page_number = ?",
        (doc_id, page_number),
    )
    if not row or not row.get("image_path") or not Path(row["image_path"]).exists():
        raise HTTPException(
            status_code=404,
            detail=f"Rendered page image for `{doc_id}` page {page_number} not found.",
        )
    return FileResponse(row["image_path"], media_type="image/png")
