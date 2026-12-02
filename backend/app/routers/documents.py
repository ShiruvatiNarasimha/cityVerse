from __future__ import annotations

from pathlib import Path
from typing import Any

import pymupdf
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.fixtures.plan_generator import (
    generate_jurisdiction_spec_pdfs,
    generate_synthetic_project_package,
)
from app.storage import db

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _ensure_seed_pdf(doc_id: str, pdf_path: Path) -> Path:
    """Regenerates lightweight seed vector PDFs on demand if `/tmp` was cold or evicted."""
    if pdf_path.exists():
        return pdf_path
    if doc_id.startswith("proj-omaha-mutated"):
        generate_synthetic_project_package(
            "proj-omaha-mutated",
            "MAPLE ST CORRIDOR RECONSTRUCTION (72ND TO 84TH)",
            variant="mutated",
            render_pngs=False,
        )
    elif doc_id.startswith("proj-omaha-compliant"):
        generate_synthetic_project_package(
            "proj-omaha-compliant",
            "72ND & DODGE ARTERIAL REHABILITATION",
            variant="compliant",
            render_pngs=False,
        )
    elif doc_id.startswith("omaha-"):
        generate_jurisdiction_spec_pdfs(render_pngs=False)
    return pdf_path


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
    if not row or not row.get("pdf_path"):
        raise HTTPException(status_code=404, detail=f"PDF file for `{doc_id}` not found.")
    pdf_file = _ensure_seed_pdf(doc_id, Path(row["pdf_path"]))
    if not pdf_file.exists():
        raise HTTPException(status_code=404, detail=f"PDF file for `{doc_id}` not found.")
    return FileResponse(
        str(pdf_file),
        media_type="application/pdf",
        filename=f"{doc_id}.pdf",
    )


@router.get("/{doc_id}/pages/{page_number}/image")
def get_document_page_image(doc_id: str, page_number: int) -> FileResponse:
    row = db.fetch_one(
        "SELECT image_path FROM document_pages WHERE document_id = ? AND page_number = ?",
        (doc_id, page_number),
    )
    if not row or not row.get("image_path"):
        raise HTTPException(
            status_code=404,
            detail=f"Rendered page image for `{doc_id}` page {page_number} not found.",
        )

    img_file = Path(row["image_path"])
    if not img_file.exists():
        p_row = db.fetch_one("SELECT pdf_path FROM project_documents WHERE id = ?", (doc_id,))
        j_row = db.fetch_one("SELECT pdf_path FROM jurisdiction_documents WHERE id = ?", (doc_id,))
        doc_row = p_row or j_row
        if doc_row and doc_row.get("pdf_path"):
            pdf_file = _ensure_seed_pdf(doc_id, Path(doc_row["pdf_path"]))
            if pdf_file.exists():
                img_file.parent.mkdir(parents=True, exist_ok=True)
                with pymupdf.open(str(pdf_file)) as pdf_doc:
                    idx = page_number - 1
                    if 0 <= idx < len(pdf_doc):
                        dpi = 120 if j_row else 144
                        pdf_doc[idx].get_pixmap(dpi=dpi).save(str(img_file))

    if not img_file.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Rendered page image for `{doc_id}` page {page_number} not found.",
        )
    return FileResponse(str(img_file), media_type="image/png")
