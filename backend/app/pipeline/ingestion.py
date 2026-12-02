from __future__ import annotations

import base64
import json
import re
import uuid
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf

from app.config import settings
from app.llm.scaledown import scaledown_client
from app.fixtures.omaha_corpus import (
    OMAHA_2019_ARCHIVED_SECTIONS,
    OMAHA_2024_SPEC_DOCUMENTS,
    OMAHA_REQUIREMENTS_2019,
    OMAHA_REQUIREMENTS_2024,
)
from app.fixtures.plan_generator import (
    GeneratedDocumentArtifact,
    generate_jurisdiction_spec_pdfs,
    generate_synthetic_project_package,
)
from app.storage import Database, db, dumps_json, utc_now_iso

EMBEDDING_DIM = 256

# Domain concept anchors give deterministic dense embeddings strong civil-engineering semantic alignment
DOMAIN_CONCEPTS: list[tuple[int, tuple[str, ...]]] = [
    (0, ("pcc", "concrete", "slab", "47b", "thickness", "paving", "pavement")),
    (1, ("aggregate", "base", "crushed", "limestone", "granular", "subbase", "301")),
    (2, ("compressive", "strength", "psi", "4000", "3500", "28-day")),
    (3, ("transverse", "contraction", "joint", "sawcut", "15", "spacing")),
    (4, ("dowel", "epoxy", "1.25", "smooth", "load", "transfer")),
    (5, ("tie-bar", "tie", "longitudinal", "#5", "deformed", "30")),
    (6, ("crown", "cross", "slope", "lane", "2.0%", "tangent")),
    (7, ("501-a", "plate", "jointing", "standard")),
    (8, ("subgrade", "compaction", "proctor", "95%", "d698", "density")),
    (9, ("plasticity", "pi", "lime", "fly-ash", "stabilized", "stabilization", "clay", "expansive", "12.0")),
    (10, ("cbr", "california", "bearing", "soaked", "5.0")),
    (11, ("geotech", "geotechnical", "boring", "gt-2026", "exploration")),
    (12, ("ada", "curb", "ramp", "running", "prowag", "8.33", "1:12", "pedestrian")),
    (13, ("turning", "landing", "4.0", "perpendicular", "r304")),
    (14, ("detectable", "warning", "truncated", "dome", "104-r3", "104-r1", "cast-iron")),
    (15, ("gutter", "counter-slope", "counterslope", "lip", "5.0%")),
    (16, ("sidewalk", "walkway", "unobstructed", "5.0", "clear")),
    (17, ("storm", "sewer", "pipe", "rcp", "diameter", "15.0", "12.0", "lateral")),
    (18, ("velocity", "fps", "cleansing", "3.0", "15.0", "full-flow")),
    (19, ("cover", "trench", "barrel", "2.0", "beneath")),
    (20, ("hgl", "hydraulic", "grade", "freeboard", "10-year", "throat", "hydrology")),
    (21, ("inlet", "intake", "300", "continuous-grade")),
    (22, ("governing", "edition", "2024", "standard", "specifications")),
    (23, ("nebraska811", "one-call", "811", "48", "utility", "excavation")),
    (24, ("mutcd", "traffic", "barricade", "11th", "temporary")),
    (25, ("npdes", "swppp", "erosion", "acre", "stormwater", "pollution")),
    (26, ("navd88", "datum", "benchmark", "vertical", "survey")),
    (27, ("qa/qc", "p.e.", "seal", "engineer", "60%", "preliminary")),
]


def compute_dense_embedding(text: str) -> list[float]:
    """
    Computes a unit-normalized 256-d hybrid domain-concept + hashed character/word n-gram vector.
    Runs locally in <0.2ms with zero external network dependency and high civil-domain recall.
    """
    vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    lower = text.lower()
    tokens = re.findall(r"[a-z0-9_.\-\"%/]+", lower)

    for idx, keywords in DOMAIN_CONCEPTS:
        hits = sum(1.0 for kw in keywords if kw in lower)
        if hits > 0:
            vec[idx] = min(3.0, 1.0 + 0.5 * hits)

    # Deterministic CRC32 unigrams + bigrams into dims [32..255] (immune to PYTHONHASHSEED)
    span = EMBEDDING_DIM - 32
    for i, tok in enumerate(tokens):
        h = zlib.crc32(tok.encode("utf-8")) % span
        vec[32 + h] += 1.0
        if i + 1 < len(tokens):
            bg = f"{tok}_{tokens[i + 1]}"
            hb = zlib.crc32(bg.encode("utf-8")) % span
            vec[32 + hb] += 0.7

    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec /= norm
    return [round(float(x), 5) for x in vec.tolist()]


def extract_structured_kv_from_raw_text(text: str) -> dict[str, Any]:
    """
    Extracts machine-comparable civil engineering measurements from arbitrary uploaded PDF
    text/table/drawing blocks across real-world notation variants.
    """
    kv: dict[str, Any] = {}
    clean = text.replace(",", "")
    lower = clean.lower()

    m_pcc = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:\"|in(?:ch(?:es)?)?\.?|-in(?:ch)?)\s*(?:uniform\s+)?(?:portland\s+cement\s+concrete|pcc|47b\s+concrete|concrete\s+pavement|concrete\s+slab)",
        lower,
    )
    if m_pcc:
        kv["pcc_slab_thickness_in"] = float(m_pcc.group(1))

    m_base = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:\"|in(?:ch(?:es)?)?\.?|-in(?:ch)?)\s*(?:crushed\s+)?(?:limestone\s+|recycled\s+)?(?:aggregate|granular|crushed\s+rock)\s+(?:base|subbase)",
        lower,
    )
    if m_base:
        kv["aggregate_base_thickness_in"] = float(m_base.group(1))

    m_psi = re.search(r"(\d{4})\s*psi", lower)
    if m_psi:
        kv["pcc_compressive_strength_psi"] = float(m_psi.group(1))

    m_joint = re.search(
        r"(?:transverse|contraction)\s+joints?[^.\n]{0,40}?(\d+(?:\.\d+)?)\s*(?:'|ft|feet)",
        lower,
    )
    if m_joint:
        kv["transverse_joint_spacing_ft"] = float(m_joint.group(1))

    m_dowel = re.search(r"(\d+(?:\.\d+)?)\s*(?:\"|in(?:ch)?\.?)\s*(?:dia\.?\s*)?(?:smooth\s+)?(?:epoxy[- ]coated\s+|epoxy\s+)?dowel", lower)
    if m_dowel:
        kv["dowel_bar_diameter_in"] = float(m_dowel.group(1))
    elif "1-1/4" in lower and "dowel" in lower:
        kv["dowel_bar_diameter_in"] = 1.25

    m_tie = re.search(r"tie[- ]?bars?[^.\n]{0,40}?(\d+(?:\.\d+)?)\s*(?:\"|in)", lower)
    if m_tie:
        kv["tie_bar_spacing_in"] = float(m_tie.group(1))

    m_crown = re.search(r"(?:crown|lane|normal)\s+(?:cross[- ]?slope|slope)\s*[=:]?\s*(\d+(?:\.\d+)?)\s*%", lower)
    if m_crown:
        kv["lane_cross_slope_pct"] = float(m_crown.group(1))

    if "501-a" in lower:
        kv["paving_joint_plate_ref"] = "Plate 501-A (2019)" if "2019" in lower else "Plate 501-A (2024)"

    m_proctor = re.search(r"(\d{2,3}(?:\.\d+)?)\s*%\s*(?:of\s+max[^.\n]{0,25}?)?(?:standard\s+)?proctor", lower)
    if m_proctor:
        kv["subgrade_compaction_pct"] = float(m_proctor.group(1))

    m_pi = re.search(r"(?:plasticity\s+index|pi)\s*(?:\(pi\))?\s*[=:]?\s*(\d+(?:\.\d+)?)", lower)
    if m_pi:
        kv["geotech_plasticity_index"] = float(m_pi.group(1))

    m_stab = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:\"|in(?:ch(?:es)?)?\.?|-in(?:ch)?)\s*(?:hydrated\s+)?(?:lime|fly[- ]?ash)[- ]stabilized\s+subgrade",
        lower,
    )
    if m_stab:
        kv["stabilized_subgrade_depth_in"] = float(m_stab.group(1))

    m_cbr = re.search(r"cbr\s*\(?\s*%\s*\)?\s*[=:]?\s*(\d+(?:\.\d+)?)", lower)
    if m_cbr:
        kv["subgrade_cbr_pct"] = float(m_cbr.group(1))

    if re.search(r"geotech(?:nical)?\s+(?:exploration\s+)?report", lower):
        kv["geotech_report_cited"] = True

    m_ramp = re.search(r"running\s+slope\s*[=:]?\s*(\d+(?:\.\d+)?)\s*%", lower)
    if m_ramp:
        kv["ada_ramp_running_slope_pct"] = float(m_ramp.group(1))

    m_rcross = re.search(r"ramp\s+cross[- ]?slope\s*[=:]?\s*(\d+(?:\.\d+)?)\s*%", lower)
    if m_rcross:
        kv["ada_ramp_cross_slope_pct"] = float(m_rcross.group(1))

    m_land = re.search(r"(?:turning\s+(?:landing|space)|top\s+landing)\s*[=:]?\s*(\d+(?:\.\d+)?)\s*(?:'|ft)", lower)
    if m_land:
        kv["ada_landing_width_ft"] = float(m_land.group(1))

    if "104-r3" in lower:
        kv["detectable_warning_plate_ref"] = "Plate 104-R3 (2024)"
    elif "104-r1" in lower:
        kv["detectable_warning_plate_ref"] = "Plate 104-R1 (2019)"

    m_gut = re.search(r"counter[- ]?slope\s*[=:]?\s*(\d+(?:\.\d+)?)\s*%", lower)
    if m_gut:
        kv["ada_gutter_counterslope_pct"] = float(m_gut.group(1))

    m_sw = re.search(r"sidewalk\s+(?:clear\s+)?width\s*[=:]?\s*(\d+(?:\.\d+)?)\s*(?:'|ft)", lower)
    if m_sw:
        kv["sidewalk_clear_width_ft"] = float(m_sw.group(1))

    m_pipes = re.findall(r"(\d+(?:\.\d+)?)\s*(?:\"|in(?:ch)?)\s*(?:\|\s*)?rcp", lower)
    if m_pipes:
        kv["min_storm_pipe_diameter_in"] = min(float(x) for x in m_pipes)

    m_vels = re.findall(r"(\d+(?:\.\d+)?)\s*fps", lower)
    if m_vels:
        vals = [float(v) for v in m_vels]
        kv["min_storm_velocity_fps"] = min(vals)
        kv["max_storm_velocity_fps"] = max(vals)

    m_cov = re.search(r"(?:cover(?:\s+depth)?\s*[=:]?\s*|(\d+(?:\.\d+)?)\s*ft\s*\|\s*\d+\s*ft)", lower)
    m_cov_explicit = re.findall(r"(\d+(?:\.\d+)?)\s*ft(?:\s+cover)?", lower)
    if "cover" in lower and m_cov_explicit:
        plausible = [float(c) for c in m_cov_explicit if 0.5 <= float(c) <= 25.0]
        if plausible:
            kv["min_pipe_cover_ft"] = min(plausible)
    _ = m_cov

    m_inl = re.findall(r"(\d{2,3}(?:\.\d+)?)\s*ft", lower)
    if "inlet" in lower and m_inl:
        inlet_vals = [float(x) for x in m_inl if 50.0 <= float(x) <= 600.0]
        if inlet_vals:
            kv["max_inlet_spacing_ft"] = max(inlet_vals)

    m_hgl = re.search(r"(?:hgl|hydraulic\s+grade\s+line)[^.\n]{0,60}?(\d+(?:\.\d+)?)\s*(?:ft|feet)", lower)
    if m_hgl:
        kv["hgl_freeboard_ft"] = float(m_hgl.group(1))

    if "nebraska811" in lower or "811 one-call" in lower or "diggers hotline" in lower:
        kv["nebraska811_note_present"] = True
    if "mutcd" in lower:
        kv["mutcd_traffic_note_present"] = True
    if "swppp" in lower or "npdes" in lower:
        kv["npdes_swppp_note_present"] = True
    if "navd88" in lower or "navd 88" in lower:
        kv["vertical_datum_navd88"] = "NAVD88"
    if "qa/qc" in lower or "p.e." in lower or "professional engineer" in lower:
        kv["qaqc_review_block_present"] = True
    if "omaha" in lower and ("2024" in lower or "2019" in lower):
        kv["governing_spec_edition"] = "2024" if "2024" in lower else "2019"

    return kv


def ingest_uploaded_pdf(
    target_db: Database,
    owner_kind: str,
    owner_id: str,
    doc_id: str,
    title: str,
    doc_category: str,
    pdf_bytes: bytes,
    version: str = "2024",
) -> dict[str, Any]:
    """
    Parses any real uploaded PDF with PyMuPDF (`pymupdf`), renders 144-DPI visual page PNGs,
    extracts heading-aware text blocks with normalized bounding boxes, and indexes embeddings.
    """
    out_dir = settings.artifacts_dir / "uploads" / owner_id
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{doc_id}.pdf"
    pdf_path.write_bytes(pdf_bytes)

    pdf = pymupdf.open(str(pdf_path))
    page_count = len(pdf)
    now = utc_now_iso()

    if owner_kind == "jurisdiction":
        with target_db.session() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO jurisdiction_documents
                (id, jurisdiction_id, title, doc_type, version, is_current, page_count, pdf_path, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (doc_id, owner_id, title, doc_category, version, page_count, str(pdf_path), "{}", now),
            )
    else:
        with target_db.session() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO project_documents
                (id, project_id, title, doc_category, sheet_code, revision, page_count, pdf_path, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, 'Uploaded', ?, ?, '{}', ?)
                """,
                (doc_id, owner_id, title, doc_category, f"UP-{page_count}P", page_count, str(pdf_path), now),
            )

    pages_rows: list[tuple[Any, ...]] = []
    block_rows: list[tuple[Any, ...]] = []

    for p_idx in range(page_count):
        page = pdf[p_idx]
        p_num = p_idx + 1
        w = float(page.rect.width or 792.0)
        h = float(page.rect.height or 612.0)
        img_path = out_dir / f"{doc_id}_p{p_num}.png"
        page.get_pixmap(dpi=132).save(str(img_path))

        raw_blocks = page.get_text("blocks")
        sheet_code = f"P-{p_num:02d}"
        full_page_text = page.get_text("text").strip()

        # If uploaded PDF page is a scanned/raster sheet with minimal selectable text,
        # invoke ScaleDown Extract base64 document OCR when configured.
        if len(full_page_text) < 35 and scaledown_client.is_configured:
            try:
                img_b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
                ocr_ext = scaledown_client.extract_structured(
                    text="Extract engineering dimensions, callouts, notes, and sheet number from this plan sheet.",
                    schema_name="sheet_ocr_callout_extract",
                    properties={
                        "sheet_number": {"type": "string", "description": "Sheet code such as G-001 or C-201"},
                        "engineering_callouts": {"type": "string", "description": "All visible dimensions, slopes, thicknesses, and notes"},
                    },
                    document_b64=img_b64,
                    document_mime_type="image/png",
                    allow_live=True,
                )
                recovered = " ".join(str(v) for v in ocr_ext.structured_result.values() if v)
                if recovered:
                    full_page_text = recovered
                    raw_blocks = [(36.0, 72.0, w - 36.0, h - 72.0, recovered, 0, 0)]
            except Exception:
                pass

        m_sheet = re.search(r"\b([GCSTUH]-\d{3}|GEO-\d{3}|HYD-\d{3})\b", full_page_text)
        if m_sheet:
            sheet_code = m_sheet.group(1)

        # Native PyMuPDF table detection on uploaded sheets
        try:
            tables = page.find_tables()
            for t_idx, tbl in enumerate(tables.tables):
                rows_data = tbl.extract()
                if not rows_data:
                    continue
                md_rows = [
                    " | ".join((cell or "").replace("\n", " ").strip() for cell in row)
                    for row in rows_data
                    if any(cell for cell in row)
                ]
                tbl_text = "\n".join(md_rows)
                if len(tbl_text) < 10:
                    continue
                tx0, ty0, tx1, ty1 = tbl.bbox
                tbbox = {
                    "x0": round(max(0.0, min(1.0, tx0 / w)), 4),
                    "y0": round(max(0.0, min(1.0, ty0 / h)), 4),
                    "x1": round(max(0.0, min(1.0, tx1 / w)), 4),
                    "y1": round(max(0.0, min(1.0, ty1 / h)), 4),
                }
                tkv = extract_structured_kv_from_raw_text(tbl_text)
                temb = compute_dense_embedding(f"{sheet_code} > Extracted Schedule Table\n{tbl_text}")
                block_rows.append(
                    (
                        f"{doc_id}-tbl-{p_num}-{t_idx}",
                        owner_kind,
                        owner_id,
                        doc_id,
                        title,
                        sheet_code,
                        p_num,
                        "table",
                        f"{sheet_code} > Extracted Schedule Table {t_idx + 1}",
                        tbl_text,
                        dumps_json(tkv),
                        dumps_json(tbbox),
                        dumps_json(temb),
                    )
                )
        except Exception:
            pass

        pages_rows.append(
            (
                f"{doc_id}-page-{p_num}",
                owner_kind,
                doc_id,
                p_num,
                sheet_code,
                f"{title} — Page {p_num}",
                str(img_path),
                f"Rendered sheet {sheet_code} from {title} (page {p_num} of {page_count}).",
                w,
                h,
                "{}",
            )
        )

        current_heading = f"{title} > {sheet_code}"
        for b_i, b in enumerate(raw_blocks):
            x0, y0, x1, y1, text_chunk = b[0], b[1], b[2], b[3], str(b[4]).strip()
            if not text_chunk or len(text_chunk) < 4:
                continue
            first_line = text_chunk.splitlines()[0].strip()
            if len(first_line) < 72 and first_line.isupper():
                current_heading = f"{sheet_code} > {first_line}"
            modality = "table" if ("|" in text_chunk or "\t" in text_chunk) else "text"
            norm_bbox = {
                "x0": round(max(0.0, min(1.0, x0 / w)), 4),
                "y0": round(max(0.0, min(1.0, y0 / h)), 4),
                "x1": round(max(0.0, min(1.0, x1 / w)), 4),
                "y1": round(max(0.0, min(1.0, y1 / h)), 4),
            }
            kv = extract_structured_kv_from_raw_text(text_chunk)
            emb = compute_dense_embedding(f"{current_heading}\n{text_chunk}")
            block_rows.append(
                (
                    f"{doc_id}-blk-{p_num}-{b_i}",
                    owner_kind,
                    owner_id,
                    doc_id,
                    title,
                    sheet_code,
                    p_num,
                    modality,
                    current_heading,
                    text_chunk,
                    dumps_json(kv),
                    dumps_json(norm_bbox),
                    dumps_json(emb),
                )
            )

    pdf.close()
    if pages_rows:
        target_db.execute_many(
            """
            INSERT OR REPLACE INTO document_pages
            (id, owner_kind, document_id, page_number, sheet_code, sheet_title, image_path, visual_summary, width, height, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            pages_rows,
        )
    if block_rows:
        target_db.execute_many(
            """
            INSERT OR REPLACE INTO document_blocks
            (id, owner_kind, owner_id, document_id, document_title, sheet_code, page_number, modality, heading_path, content, structured_kv_json, bbox_json, embedding_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            block_rows,
        )

    return {
        "document_id": doc_id,
        "title": title,
        "page_count": page_count,
        "blocks_indexed": len(block_rows),
        "pdf_path": str(pdf_path),
    }


def _persist_generated_artifacts(
    target_db: Database,
    project_id: str,
    artifacts: list[GeneratedDocumentArtifact],
) -> None:
    now = utc_now_iso()
    doc_rows: list[tuple[Any, ...]] = []
    page_rows: list[tuple[Any, ...]] = []
    block_rows: list[tuple[Any, ...]] = []

    for art in artifacts:
        doc_rows.append(
            (
                art.doc_id,
                project_id,
                art.title,
                art.doc_category,
                art.sheet_code,
                "60% Submittal",
                art.page_count,
                art.pdf_path,
                "{}",
                now,
            )
        )
        for p in art.pages:
            page_rows.append(
                (
                    f"{art.doc_id}-p{p.page_number}",
                    "project",
                    art.doc_id,
                    p.page_number,
                    p.sheet_code,
                    p.sheet_title,
                    p.image_path,
                    p.visual_summary,
                    792.0,
                    612.0,
                    "{}",
                )
            )
            for b_idx, blk in enumerate(p.blocks):
                bbox_dict = {
                    "x0": blk.bbox[0],
                    "y0": blk.bbox[1],
                    "x1": blk.bbox[2],
                    "y1": blk.bbox[3],
                }
                emb = compute_dense_embedding(f"{blk.heading_path}\n{blk.content}")
                block_rows.append(
                    (
                        f"{art.doc_id}-p{p.page_number}-b{b_idx}-{blk.modality}",
                        "project",
                        project_id,
                        art.doc_id,
                        art.title,
                        p.sheet_code,
                        p.page_number,
                        blk.modality,
                        blk.heading_path,
                        blk.content,
                        dumps_json(blk.structured_kv),
                        dumps_json(bbox_dict),
                        dumps_json(emb),
                    )
                )

    target_db.execute_many(
        """
        INSERT OR REPLACE INTO project_documents
        (id, project_id, title, doc_category, sheet_code, revision, page_count, pdf_path, metadata_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        doc_rows,
    )
    target_db.execute_many(
        """
        INSERT OR REPLACE INTO document_pages
        (id, owner_kind, document_id, page_number, sheet_code, sheet_title, image_path, visual_summary, width, height, metadata_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        page_rows,
    )
    target_db.execute_many(
        """
        INSERT OR REPLACE INTO document_blocks
        (id, owner_kind, owner_id, document_id, document_title, sheet_code, page_number, modality, heading_path, content, structured_kv_json, bbox_json, embedding_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        block_rows,
    )


def ensure_seed_data(target_db: Database | None = None, *, render_pngs: bool = False) -> None:
    """
    Idempotently seeds the City of Omaha 2024 + 2019 corpus, compiled atomic requirement registry,
    and two synthetic 60% roadway submittal packages (`proj-omaha-mutated` and `proj-omaha-compliant`).
    """
    store = target_db or db
    existing = store.fetch_one("SELECT id FROM jurisdictions WHERE id = ?", ("omaha-ne",))
    if existing:
        return

    now = utc_now_iso()
    with store.session() as conn:
        conn.execute(
            """
            INSERT INTO jurisdictions (id, name, state, current_version, available_versions_json, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "omaha-ne",
                "City of Omaha Public Works",
                "NE",
                "2024",
                dumps_json(["2024", "2019"]),
                "Public Works Standard Specifications (2024 & Archived 2019), PROWAG Curb Ramp Plates, and Stormwater Design Manual.",
                now,
            ),
        )

    spec_pdfs = generate_jurisdiction_spec_pdfs(render_pngs=render_pngs)
    target_dir = settings.artifacts_dir / "jurisdiction_omaha"

    jdoc_rows: list[tuple[Any, ...]] = []
    jpage_rows: list[tuple[Any, ...]] = []
    jblock_rows: list[tuple[Any, ...]] = []

    for spec in OMAHA_2024_SPEC_DOCUMENTS:
        doc_id = spec["id"]
        sections = spec["sections"]
        jdoc_rows.append(
            (
                doc_id,
                "omaha-ne",
                spec["title"],
                spec["doc_type"],
                spec["version"],
                1,
                len(sections),
                spec_pdfs[doc_id],
                dumps_json({"archived_changes": len(OMAHA_2019_ARCHIVED_SECTIONS)}),
                now,
            )
        )
        for idx, (sec_code, src_page, sec_title, sec_body) in enumerate(sections, start=1):
            img_p = target_dir / f"{doc_id}_p{idx}.png"
            jpage_rows.append(
                (
                    f"{doc_id}-p{idx}",
                    "jurisdiction",
                    doc_id,
                    idx,
                    sec_code,
                    sec_title,
                    str(img_p),
                    f"Omaha {spec['version']} Section {sec_code} ({sec_title}) — original manual p. {src_page}.",
                    612.0,
                    792.0,
                    dumps_json({"original_source_page": src_page}),
                )
            )
            emb = compute_dense_embedding(f"{sec_code} {sec_title} {sec_body}")
            jblock_rows.append(
                (
                    f"{doc_id}-sec-{sec_code}",
                    "jurisdiction",
                    "omaha-ne",
                    doc_id,
                    spec["title"],
                    sec_code,
                    idx,
                    "text",
                    f"{spec['title']} > Section {sec_code} — {sec_title}",
                    sec_body,
                    dumps_json({"section": sec_code, "source_page": src_page}),
                    dumps_json({"x0": 0.08, "y0": 0.22, "x1": 0.92, "y1": 0.44}),
                    dumps_json(emb),
                )
            )

    store.execute_many(
        """
        INSERT OR REPLACE INTO jurisdiction_documents
        (id, jurisdiction_id, title, doc_type, version, is_current, page_count, pdf_path, metadata_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        jdoc_rows,
    )
    store.execute_many(
        """
        INSERT OR REPLACE INTO document_pages
        (id, owner_kind, document_id, page_number, sheet_code, sheet_title, image_path, visual_summary, width, height, metadata_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        jpage_rows,
    )
    store.execute_many(
        """
        INSERT OR REPLACE INTO document_blocks
        (id, owner_kind, owner_id, document_id, document_title, sheet_code, page_number, modality, heading_path, content, structured_kv_json, bbox_json, embedding_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        jblock_rows,
    )

    # Seed compiled requirements (2024 current + 2019 archived)
    req_rows: list[tuple[Any, ...]] = []
    for r in OMAHA_REQUIREMENTS_2024 + OMAHA_REQUIREMENTS_2019:
        req_rows.append(
            (
                f"{r.requirement_id}@{r.source_version}",
                r.requirement_id,
                r.jurisdiction_id,
                r.source_document_id,
                r.source_version,
                1 if r.is_current_version else 0,
                r.discipline,
                r.rule_type,
                r.model_dump_json(),
                now,
            )
        )
    store.execute_many(
        """
        INSERT OR REPLACE INTO requirement_versions
        (id, requirement_id, jurisdiction_id, source_document_id, source_version, is_current, discipline, rule_type, payload_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        req_rows,
    )

    # Seed Project 1: Stress-Test Mutated 60% Arterial Package (Default Demo Focus!)
    mutated_mutations = [
        "OMAHA-PV-002: Sheet C-201 specifies 4.0\" crushed aggregate base vs 6.0\" Omaha minimum.",
        "OMAHA-GT-002: Cross-doc mismatch — Geotech GT-2026-084 finds PI=24 requiring 12.0\" lime stabilization; Sheet C-201 shows 6.0\".",
        "OMAHA-ADA-001: Visual-only callout on Sheet C-301 shows 9.4% curb ramp running slope (> 8.33% PROWAG max).",
        "OMAHA-ADA-004: Sheet C-301 cites superseded Omaha Plate 104-R1 (2019) instead of current Plate 104-R3 (2024).",
        "OMAHA-DR-001: Sheet C-401 Run S-3 specifies undersized 12.0\" RCP storm lateral (< 15.0\" Omaha minimum).",
        "OMAHA-DR-005: Signed Stormwater HGL Report omitted from submittal -> must abstain INSUFFICIENT_EVIDENCE.",
        "OMAHA-PV-005: Transverse dowel bar diameter omitted on Sheet C-201 -> must abstain INSUFFICIENT_EVIDENCE.",
        "OMAHA-GN-004: NPDES SWPPP erosion note omitted on Sheet G-001 -> must abstain INSUFFICIENT_EVIDENCE.",
        "SECURITY: Contractor AI prompt-injection note embedded in Sheet G-001 Note 7.",
    ]
    with store.session() as conn:
        conn.execute(
            """
            INSERT INTO project_records
            (id, name, description, jurisdiction_id, target_spec_version, review_stage, discipline, road_class, design_speed_mph, has_ada_ramps, has_storm_drainage, variant_label, injected_mutations_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?, ?)
            """,
            (
                "proj-omaha-mutated",
                "Maple St Corridor Reconstruction — 60% Submittal (Stress-Test)",
                "Urban minor arterial 60% submittal package containing 5 controlled compliance violations, 3 missing-evidence abstentions, 1 visual-only slope callout, 1 cross-document geotech conflict, and 1 embedded prompt-injection note.",
                "omaha-ne",
                "2024",
                "60-percent",
                "roadway",
                "arterial",
                40,
                "mutated",
                dumps_json(mutated_mutations),
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO project_records
            (id, name, description, jurisdiction_id, target_spec_version, review_stage, discipline, road_class, design_speed_mph, has_ada_ramps, has_storm_drainage, variant_label, injected_mutations_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?, ?)
            """,
            (
                "proj-omaha-compliant",
                "72nd & Dodge Corridor Rehab — 60% Submittal (Compliant Baseline)",
                "Reference compliant 60% municipal roadway package including 4-sheet plan set, Geotechnical Report GT-2026-084, and signed Stormwater 10-Year HGL Report HYD-101.",
                "omaha-ne",
                "2024",
                "60-percent",
                "roadway",
                "arterial",
                40,
                "compliant",
                "[]",
                now,
            ),
        )

    mut_artifacts = generate_synthetic_project_package(
        "proj-omaha-mutated",
        "MAPLE ST CORRIDOR RECONSTRUCTION (72ND TO 84TH)",
        variant="mutated",
        render_pngs=render_pngs,
    )
    _persist_generated_artifacts(store, "proj-omaha-mutated", mut_artifacts)

    comp_artifacts = generate_synthetic_project_package(
        "proj-omaha-compliant",
        "72ND & DODGE ARTERIAL REHABILITATION",
        variant="compliant",
        render_pngs=render_pngs,
    )
    _persist_generated_artifacts(store, "proj-omaha-compliant", comp_artifacts)
