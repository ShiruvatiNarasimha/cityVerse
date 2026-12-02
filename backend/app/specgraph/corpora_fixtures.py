from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pymupdf

from app.config import settings
from app.pipeline.ingestion import compute_dense_embedding
from app.storage import Database, db, dumps_json, utc_now_iso


def _render_edition_pdf_and_pages(
    corpus_id: str,
    jurisdiction_label: str,
    edition: str,
    seal_note: str,
    items: list[dict[str, Any]],
    out_dir: Path,
    *,
    render_pngs: bool = False,
) -> tuple[str, str, dict[str, str]]:
    """
    Renders a multi-page municipal standard edition PDF, computes its exact SHA-256 hash,
    and saves 132-DPI page PNGs for the Three-Pane Old-vs-New visual bbox viewer.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{corpus_id}.pdf"
    doc = pymupdf.open()
    img_map: dict[str, str] = {}

    for idx, item in enumerate(items, start=1):
        page = doc.new_page(width=612, height=792)
        page.draw_rect(pymupdf.Rect(0, 0, 612, 792), fill=(0.985, 0.980, 0.968))
        page.draw_rect(pymupdf.Rect(34, 34, 578, 758), color=(0.74, 0.71, 0.66), width=0.9)

        page.insert_text(
            pymupdf.Point(48, 60),
            f"{jurisdiction_label.upper()}  |  EDITION {edition}  |  PAGE {item['page']}",
            fontsize=8.2,
            fontname="cour",
            color=(0.40, 0.38, 0.35),
        )
        page.insert_text(
            pymupdf.Point(48, 82),
            item["doc_title"],
            fontsize=10.5,
            fontname="helv",
            color=(0.10, 0.09, 0.08),
        )
        page.draw_line(pymupdf.Point(48, 96), pymupdf.Point(564, 96), color=(0.80, 0.77, 0.72), width=0.7)

        # Highlighted normative clause region at normalized bbox [0.08, 0.20, 0.92, 0.50]
        is_stale_or_changed = item.get("highlight_signal", False)
        border_col = (0.70, 0.23, 0.10) if is_stale_or_changed else (0.18, 0.42, 0.31)
        fill_col = (0.99, 0.955, 0.94) if is_stale_or_changed else (0.95, 0.98, 0.96)
        box = pymupdf.Rect(49, 158, 563, 396)
        page.draw_rect(box, color=border_col, fill=fill_col, width=1.1)

        page.insert_text(
            pymupdf.Point(62, 184),
            f"{item['section_path']} — {item['title'].upper()}",
            fontsize=9.5,
            fontname="cour",
            color=border_col,
        )
        page.insert_textbox(
            pymupdf.Rect(62, 200, 548, 336),
            item["text"],
            fontsize=10.0,
            fontname="helv",
            color=(0.12, 0.11, 0.10),
        )
        refs = ", ".join(item.get("references", [])) or "None"
        page.insert_text(
            pymupdf.Point(62, 368),
            f"REFERENCED PLATES / STANDARDS: {refs}   |   STRENGTH: {item.get('strength', 'SHALL')}",
            fontsize=8.0,
            fontname="cour",
            color=(0.35, 0.33, 0.30),
        )

        if item.get("comment_record"):
            cbox = pymupdf.Rect(49, 424, 563, 520)
            page.draw_rect(cbox, color=(0.54, 0.35, 0.0), fill=(0.99, 0.975, 0.93), width=0.8)
            page.insert_text(
                pymupdf.Point(62, 444),
                "PUBLIC STANDARDS COMMENT / RESOLUTION RECORD",
                fontsize=8.2,
                fontname="cour",
                color=(0.54, 0.35, 0.0),
            )
            page.insert_textbox(
                pymupdf.Rect(62, 456, 548, 512),
                item["comment_record"],
                fontsize=8.6,
                fontname="helv",
                color=(0.20, 0.18, 0.15),
            )

        page.insert_textbox(
            pymupdf.Rect(48, 712, 564, 750),
            seal_note,
            fontsize=7.2,
            fontname="cour",
            color=(0.45, 0.42, 0.38),
        )

        img_file = out_dir / f"{corpus_id}_item_{idx}.png"
        if render_pngs:
            page.get_pixmap(dpi=126).save(str(img_file))
        img_map[item["section_id"]] = str(img_file)

    pdf_bytes = doc.tobytes()
    doc.save(str(pdf_path))
    doc.close()
    sha256_hex = hashlib.sha256(pdf_bytes).hexdigest()
    return str(pdf_path), sha256_hex, img_map


OMAHA_2020_ITEMS: list[dict[str, Any]] = [
    {
        "section_id": "701.04",
        "section_path": "Division 700 > Section 701.04",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 284,
        "title": "Sanitary Sewer Wye & Saddle Tap Connections",
        "text": "All sanitary-sewer service lateral taps into existing vitrified clay or PVC mains shall be constructed in accordance with Standard Plate 700-23 and bedded in Class I crushed rock.",
        "subject": "Sanitary sewer service tap connection",
        "predicate": "sanitary_sewer_tap_plate_ref",
        "comparator": "==",
        "expected_value": "Standard Plate 700-23",
        "numeric_value": None,
        "unit": None,
        "references": ["PLATE:omaha-ne:2020:700-23"],
        "applicability": ["sanitary_sewer", "utilities"],
        "highlight_signal": True,
    },
    {
        "section_id": "701.08",
        "section_path": "Division 700 > Section 701.08",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 289,
        "title": "Sanitary Service Trench Bedding Envelope",
        "text": "Granular haunching around sanitary service saddles shall extend 6 inches above crown per Standard Plate 700-23.",
        "subject": "Sanitary service saddle trench bedding",
        "predicate": "saddle_bedding_plate_ref",
        "comparator": "==",
        "expected_value": "Standard Plate 700-23",
        "numeric_value": 6.0,
        "unit": "in",
        "references": ["PLATE:omaha-ne:2020:700-23"],
        "applicability": ["sanitary_sewer"],
        "highlight_signal": True,
    },
    {
        "section_id": "702.09",
        "section_path": "Division 700 > Section 702.09",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 301,
        "title": "External Sanitary Manhole Drop Assembly",
        "text": "Where invert drop exceeds 24 inches, construct external drop pipe assembly per Omaha Standard Plate 700-19.",
        "subject": "External sanitary manhole drop assembly",
        "predicate": "manhole_drop_plate_ref",
        "comparator": "==",
        "expected_value": "Standard Plate 700-19",
        "numeric_value": 24.0,
        "unit": "in",
        "references": ["PLATE:omaha-ne:2020:700-19"],
        "applicability": ["sanitary_sewer"],
        "highlight_signal": True,
    },
    {
        "section_id": "501.03",
        "section_path": "Division 500 > Section 501.03",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 136,
        "title": "Arterial PCC Pavement Slab Thickness",
        "text": "Arterial street Portland Cement Concrete (PCC) pavement slabs shall have a minimum uniform thickness of 8.0 inches.",
        "subject": "Arterial PCC pavement slab thickness",
        "predicate": "pcc_slab_thickness_in",
        "comparator": ">=",
        "expected_value": "8.0 in",
        "numeric_value": 8.0,
        "unit": "in",
        "references": ["PLATE:omaha-ne:2020:501-A"],
        "applicability": ["roadway", "arterial"],
        "highlight_signal": True,
    },
    {
        "section_id": "301.02",
        "section_path": "Division 300 > Section 301.02",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 112,
        "title": "Crushed Aggregate Base Course Thickness",
        "text": "Arterial PCC pavements shall be placed over a compacted crushed limestone base course at least 4.0 inches thick.",
        "subject": "Crushed aggregate base course thickness",
        "predicate": "aggregate_base_thickness_in",
        "comparator": ">=",
        "expected_value": "4.0 in",
        "numeric_value": 4.0,
        "unit": "in",
        "references": [],
        "applicability": ["roadway", "arterial"],
        "highlight_signal": True,
    },
    {
        "section_id": "501.04",
        "section_path": "Division 500 > Section 501.04",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 139,
        "title": "PCC 28-Day Compressive Strength",
        "text": "Municipal paving concrete on arterial streets shall achieve a minimum 28-day compressive strength of 3500 psi.",
        "subject": "Arterial paving concrete 28-day strength",
        "predicate": "pcc_compressive_strength_psi",
        "comparator": ">=",
        "expected_value": "3500 psi",
        "numeric_value": 3500.0,
        "unit": "psi",
        "references": [],
        "applicability": ["roadway", "paving"],
        "highlight_signal": True,
    },
    {
        "section_id": "PLATE-104",
        "section_path": "Standard Plates > Curb Ramp Plate 104-R1",
        "doc_family": "standard_plates",
        "doc_title": "Omaha Standard Plates Archive (2020)",
        "page": 21,
        "title": "Detectable Warning Curb Ramp Panel Detail",
        "text": "Install polymer/composite truncated dome detectable warning tile extending a minimum of 20 inches in the direction of travel per Plate 104-R1.",
        "subject": "Detectable warning panel depth & material",
        "predicate": "detectable_warning_depth_in",
        "comparator": ">=",
        "expected_value": "20.0 in (Polymer Plate 104-R1)",
        "numeric_value": 20.0,
        "unit": "in",
        "references": ["PLATE:omaha-ne:2020:104-R1"],
        "applicability": ["roadway", "ada"],
        "highlight_signal": True,
    },
    {
        "section_id": "SW-402.1",
        "section_path": "Stormwater Manual > Section SW-402.1",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Stormwater Design Manual (2020 Archive)",
        "page": 33,
        "title": "Minimum Public Storm Sewer Lateral Diameter",
        "text": "Curb-inlet storm leads under 40 feet in length may utilize 12.0-inch diameter Reinforced Concrete Pipe (RCP Class III).",
        "subject": "Minimum public storm sewer pipe diameter",
        "predicate": "min_storm_pipe_diameter_in",
        "comparator": ">=",
        "expected_value": "12.0 in",
        "numeric_value": 12.0,
        "unit": "in",
        "references": [],
        "applicability": ["roadway", "drainage"],
        "highlight_signal": True,
    },
    {
        "section_id": "601.02",
        "section_path": "Division 600 > Section 601.02",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 244,
        "title": "Temporary Traffic Control Federal MUTCD Edition",
        "text": "All work-zone signing and channelizing devices shall conform to the 2009 Federal MUTCD.",
        "subject": "Temporary traffic control MUTCD edition",
        "predicate": "mutcd_edition_ref",
        "comparator": "==",
        "expected_value": "FHWA MUTCD 2009",
        "numeric_value": None,
        "unit": None,
        "references": ["FED:FHWA:MUTCD-2009"],
        "applicability": ["roadway", "traffic"],
        "highlight_signal": True,
    },
    {
        "section_id": "501.18",
        "section_path": "Division 500 > Section 501.18",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 161,
        "title": "Wet Burlap Curing Blanket Option",
        "text": "Contractors may cure fresh arterial concrete exclusively with wet burlap blankets kept saturated for 48 hours.",
        "subject": "Wet burlap concrete curing blanket option",
        "predicate": "wet_burlap_curing_allowed",
        "comparator": "==",
        "expected_value": "Allowed (48 hr)",
        "numeric_value": 48.0,
        "unit": "hr",
        "references": [],
        "applicability": ["roadway", "paving"],
        "highlight_signal": True,
    },
    {
        "section_id": "105.08",
        "section_path": "Division 100 > Section 105.08",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 27,
        "title": "Nebraska811 Utility Locate Notice",
        "text": "The Contractor must notify the Nebraska811 One-Call center at least 48 hours before commencing excavation.",
        "subject": "Nebraska811 One-Call advance notice",
        "predicate": "nebraska811_notice_hr",
        "comparator": ">=",
        "expected_value": "48.0 hr",
        "numeric_value": 48.0,
        "unit": "hr",
        "references": [],
        "applicability": ["roadway", "utilities"],
    },
    {
        "section_id": "204.07",
        "section_path": "Division 200 > Section 204.07",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 84,
        "title": "Subgrade Compaction Standard Proctor",
        "text": "Top 12 inches of roadway subgrade shall be compacted to not less than 95.0 percent of ASTM D698 maximum dry density.",
        "subject": "Roadway subgrade compaction density",
        "predicate": "subgrade_compaction_pct",
        "comparator": ">=",
        "expected_value": "95.0 %",
        "numeric_value": 95.0,
        "unit": "%",
        "references": [],
        "applicability": ["roadway", "earthwork"],
    },
    {
        "section_id": "408.11",
        "section_path": "Division 400 > Section 408.11",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2020 Archive)",
        "page": 127,
        "title": "Historic Brick Paver Street Salvage",
        "text": "Where existing vitrified brick streets are disturbed in historic districts, salvage whole pavers on pallets for City yard delivery.",
        "subject": "Historic brick street salvage & relay",
        "predicate": "historic_brick_treatment",
        "comparator": "==",
        "expected_value": "Salvage to City yard",
        "numeric_value": None,
        "unit": None,
        "references": [],
        "applicability": ["roadway", "historic"],
    },
]

OMAHA_2024_ITEMS: list[dict[str, Any]] = [
    {
        "section_id": "701.04",
        "section_path": "Division 700 > Section 701.04",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 292,
        "title": "Sanitary Sewer Wye & Saddle Tap Connections",
        "text": "All sanitary-sewer service lateral taps into existing vitrified clay or PVC mains shall be constructed in accordance with Standard Plate 700-02 and bedded in Class I crushed rock.",
        "subject": "Sanitary sewer service tap connection",
        "predicate": "sanitary_sewer_tap_plate_ref",
        "comparator": "==",
        "expected_value": "Standard Plate 700-02",
        "numeric_value": None,
        "unit": None,
        "references": ["PLATE:omaha-ne:2024:700-02"],
        "applicability": ["sanitary_sewer", "utilities"],
        "highlight_signal": True,
        "comment_record": "Omaha Public Standards Review Comment & City Resolution (2024 Update): Reviewer flagged that Section 700 sanitary-sewer tap text still referenced obsolete Standard Plate 700-23 after Section 700 plate renumbering. City Response: Specification modified to reference Standard Plate 700-02.",
    },
    {
        "section_id": "701.08",
        "section_path": "Division 700 > Section 701.08",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 297,
        "title": "Sanitary Service Trench Bedding Envelope",
        "text": "Granular haunching around sanitary service saddles shall extend 6 inches above crown per Standard Plate 700-02.",
        "subject": "Sanitary service saddle trench bedding",
        "predicate": "saddle_bedding_plate_ref",
        "comparator": "==",
        "expected_value": "Standard Plate 700-02",
        "numeric_value": 6.0,
        "unit": "in",
        "references": ["PLATE:omaha-ne:2024:700-02"],
        "applicability": ["sanitary_sewer"],
        "highlight_signal": True,
        "comment_record": "Omaha 2024 Section 700 Plate Audit: Updated companion saddle bedding reference from retired 700-23 to 700-02.",
    },
    {
        "section_id": "702.09",
        "section_path": "Division 700 > Section 702.09",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 309,
        "title": "Internal/External Sanitary Manhole Drop Assembly",
        "text": "Where invert drop exceeds 24 inches, construct drop connection per Wastewater Collection System Design Manual; former Standard Plate 700-19 has been withdrawn without direct single-plate replacement.",
        "subject": "External sanitary manhole drop assembly",
        "predicate": "manhole_drop_plate_ref",
        "comparator": "==",
        "expected_value": "Wastewater Manual (Plate 700-19 Deleted)",
        "numeric_value": 24.0,
        "unit": "in",
        "references": [],
        "applicability": ["sanitary_sewer"],
        "highlight_signal": True,
        "comment_record": "Omaha Public Review Comment: Several Section 700 clauses pointed to plates withdrawn in the 2024 plate set (700-19 retired).",
    },
    {
        "section_id": "501.03",
        "section_path": "Division 500 > Section 501.03",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 142,
        "title": "Arterial PCC Pavement Slab Thickness",
        "text": "Arterial street Portland Cement Concrete (PCC) pavement slabs shall have a minimum uniform thickness of 9.0 inches.",
        "subject": "Arterial PCC pavement slab thickness",
        "predicate": "pcc_slab_thickness_in",
        "comparator": ">=",
        "expected_value": "9.0 in",
        "numeric_value": 9.0,
        "unit": "in",
        "references": ["PLATE:omaha-ne:2024:501-A"],
        "applicability": ["roadway", "arterial"],
        "highlight_signal": True,
        "comment_record": "Omaha 2024 Standards Memo (Division 500): Raised minimum arterial PCC slab thickness from 8.0 in to 9.0 in.",
    },
    {
        "section_id": "301.02",
        "section_path": "Division 300 > Section 301.02",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 118,
        "title": "Crushed Aggregate Base Course Thickness",
        "text": "Arterial Portland Cement Concrete (PCC) pavements shall be supported on a crushed limestone or recycled concrete aggregate base course with a minimum compacted thickness of 6.0 inches.",
        "subject": "Crushed aggregate base course thickness",
        "predicate": "aggregate_base_thickness_in",
        "comparator": ">=",
        "expected_value": "6.0 in",
        "numeric_value": 6.0,
        "unit": "in",
        "references": [],
        "applicability": ["roadway", "arterial"],
        "highlight_signal": True,
        "comment_record": "Omaha 2024 Standards Memo (Granular Courses): Increased minimum arterial crushed aggregate base from 4.0 in to 6.0 in.",
    },
    {
        "section_id": "501.04",
        "section_path": "Division 500 > Section 501.04",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 145,
        "title": "PCC 28-Day Compressive Strength",
        "text": "Class 47B municipal paving concrete on arterial roadways shall achieve a minimum 28-day compressive strength of 4000 psi.",
        "subject": "Arterial paving concrete 28-day strength",
        "predicate": "pcc_compressive_strength_psi",
        "comparator": ">=",
        "expected_value": "4000 psi",
        "numeric_value": 4000.0,
        "unit": "psi",
        "references": [],
        "applicability": ["roadway", "paving"],
        "highlight_signal": True,
    },
    {
        "section_id": "PLATE-104",
        "section_path": "Standard Plates > Curb Ramp Plate 104-R3",
        "doc_family": "standard_plates",
        "doc_title": "Omaha Standard Plates (2024 Current)",
        "page": 24,
        "title": "Detectable Warning Curb Ramp Panel Detail",
        "text": "Install unpainted cast-iron truncated dome detectable warning panels extending a minimum of 24 inches in the direction of pedestrian travel per Omaha Standard Plate 104-R3 (superseding Plate 104-R1).",
        "subject": "Detectable warning panel depth & material",
        "predicate": "detectable_warning_depth_in",
        "comparator": ">=",
        "expected_value": "24.0 in (Cast-Iron Plate 104-R3)",
        "numeric_value": 24.0,
        "unit": "in",
        "references": ["PLATE:omaha-ne:2024:104-R3"],
        "applicability": ["roadway", "ada"],
        "highlight_signal": True,
        "comment_record": "PROWAG / Omaha 2024 Plate 104-R3 update: Changed panel depth from 20\" to 24\" minimum and mandated cast-iron over polymer.",
    },
    {
        "section_id": "SW-402.1",
        "section_path": "Stormwater Manual > Section SW-402.1",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Stormwater Design Manual (2024 Current)",
        "page": 37,
        "title": "Minimum Public Storm Sewer Lateral Diameter",
        "text": "Public storm sewer mains and curb-inlet laterals within street right-of-way shall be RCP Class III with an inside diameter of at least 15.0 inches.",
        "subject": "Minimum public storm sewer pipe diameter",
        "predicate": "min_storm_pipe_diameter_in",
        "comparator": ">=",
        "expected_value": "15.0 in",
        "numeric_value": 15.0,
        "unit": "in",
        "references": [],
        "applicability": ["roadway", "drainage"],
        "highlight_signal": True,
    },
    {
        "section_id": "601.02",
        "section_path": "Division 600 > Section 601.02",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 251,
        "title": "Temporary Traffic Control Federal MUTCD Edition",
        "text": "All new or reconstructed traffic control devices shall conform to FHWA MUTCD 11th Edition with Revision 1 (effective March 5, 2026); existing devices follow phased compliance schedules.",
        "subject": "Temporary traffic control MUTCD edition",
        "predicate": "mutcd_edition_ref",
        "comparator": "==",
        "expected_value": "FHWA MUTCD 11th Ed Rev 1 (2026)",
        "numeric_value": None,
        "unit": None,
        "references": ["FED:FHWA:MUTCD-11-REV1"],
        "applicability": ["roadway", "traffic"],
        "highlight_signal": True,
    },
    {
        "section_id": "205.04",
        "section_path": "Division 200 > Section 205.04",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 91,
        "title": "Expansive Clay Subgrade Stabilization (PI > 18)",
        "text": "Where the Geotechnical Report identifies high-plasticity clay subgrade with Plasticity Index (PI) > 18, the typical pavement section shall specify at least 12.0 inches of lime or fly-ash stabilized subgrade.",
        "subject": "Expansive clay stabilized subgrade depth",
        "predicate": "stabilized_subgrade_depth_in",
        "comparator": ">=",
        "expected_value": "12.0 in",
        "numeric_value": 12.0,
        "unit": "in",
        "conditions": ["PI > 18"],
        "references": [],
        "applicability": ["roadway", "geotech"],
        "highlight_signal": True,
    },
    {
        "section_id": "105.08",
        "section_path": "Division 100 > Section 105.08",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 29,
        "title": "Nebraska811 Utility Locate Notice",
        "text": "Prior to any excavation work, the Contractor shall contact Nebraska811 One-Call a minimum of 48 hours in advance.",
        "subject": "Nebraska811 One-Call advance notice",
        "predicate": "nebraska811_notice_hr",
        "comparator": ">=",
        "expected_value": "48.0 hr",
        "numeric_value": 48.0,
        "unit": "hr",
        "references": [],
        "applicability": ["roadway", "utilities"],
    },
    {
        "section_id": "205.03",
        "section_path": "Division 200 > Section 205.03 (Renumbered from 204.07)",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 88,
        "title": "Subgrade Compaction Standard Proctor",
        "text": "Roadway subgrade within the top 12 inches shall be compacted to at least 95.0 percent of ASTM D698 maximum dry density.",
        "subject": "Roadway subgrade compaction density",
        "predicate": "subgrade_compaction_pct",
        "comparator": ">=",
        "expected_value": "95.0 %",
        "numeric_value": 95.0,
        "unit": "%",
        "references": [],
        "applicability": ["roadway", "earthwork"],
    },
    {
        "section_id": "408.11",
        "section_path": "Division 400 > Section 408.11",
        "doc_family": "standard_specifications",
        "doc_title": "Omaha Standard Specifications for Public Works Construction (2024 Current)",
        "page": 131,
        "title": "Historic Brick Paver Street Rehabilitation & Relay",
        "text": "Disturbed historic brick corridors shall either be relaid in-kind over a drained PCC base or salvaged per Heritage Preservation Commission project-specific determination.",
        "subject": "Historic brick street salvage & relay",
        "predicate": "historic_brick_treatment",
        "comparator": "==",
        "expected_value": "Relaid in-kind OR Commission determination",
        "numeric_value": None,
        "unit": None,
        "references": [],
        "extraction_confidence": 0.71,
        "applicability": ["roadway", "historic"],
        "highlight_signal": True,
    },
]

# ── City of Lincoln, NE (2020 Historical vs 2026 Current + Special Provisions) ─

LINCOLN_2020_ITEMS: list[dict[str, Any]] = [
    {
        "section_id": "CH3-3.04",
        "section_path": "Chapter 3 > Section 3.04",
        "doc_family": "standard_specifications",
        "doc_title": "City of Lincoln Standard Specifications (2020 Edition)",
        "page": 94,
        "title": "Arterial Street Concrete Pavement Thickness",
        "text": "Arterial concrete street pavements in the City of Lincoln shall have a minimum slab thickness of 8.5 inches.",
        "subject": "Arterial PCC pavement slab thickness",
        "predicate": "lincoln_arterial_pcc_in",
        "comparator": ">=",
        "expected_value": "8.5 in",
        "numeric_value": 8.5,
        "unit": "in",
        "references": ["PLATE:lincoln-ne:2020:LSP-301"],
        "applicability": ["roadway", "arterial"],
        "highlight_signal": True,
    },
    {
        "section_id": "CH5-5.02",
        "section_path": "Chapter 5 > Section 5.02",
        "doc_family": "standard_specifications",
        "doc_title": "City of Lincoln Standard Specifications (2020 Edition)",
        "page": 148,
        "title": "Paving Concrete Slump & Entrained Air",
        "text": "Slipform L-4000 paving concrete shall maintain a maximum slump of 2.5 inches with 6.0% to 8.5% entrained air.",
        "subject": "Paving concrete maximum slump",
        "predicate": "paving_slump_max_in",
        "comparator": "<=",
        "expected_value": "2.5 in",
        "numeric_value": 2.5,
        "unit": "in",
        "references": [],
        "applicability": ["roadway", "paving"],
        "highlight_signal": True,
    },
    {
        "section_id": "CH4-4.11",
        "section_path": "Chapter 4 > Section 4.11",
        "doc_family": "standard_specifications",
        "doc_title": "City of Lincoln Standard Specifications (2020 Edition)",
        "page": 119,
        "title": "Pedestrian Curb Ramp Standard Plan Reference",
        "text": "Sidewalk curb ramps at street intersections shall be constructed in accordance with Lincoln Standard Plan LSP-312.",
        "subject": "Pedestrian curb ramp standard plan",
        "predicate": "lincoln_curb_ramp_plan_ref",
        "comparator": "==",
        "expected_value": "LSP-312",
        "numeric_value": None,
        "unit": None,
        "references": ["PLATE:lincoln-ne:2020:LSP-312"],
        "applicability": ["roadway", "ada"],
        "highlight_signal": True,
    },
    {
        "section_id": "CH7-7.06",
        "section_path": "Chapter 7 > Section 7.06",
        "doc_family": "standard_plates",
        "doc_title": "City of Lincoln Standard Plans (2020 Edition)",
        "page": 212,
        "title": "Storm Curb Inlet Frame & Hood (Lincoln Plan 700-02)",
        "text": "Install cast-iron curb inlet hood and throat frame per Lincoln Standard Plan 700-02 (stormwater drainage structure, distinct from Omaha sewer plates) with 5.0-inch throat opening.",
        "subject": "Storm curb inlet throat opening",
        "predicate": "lincoln_inlet_throat_in",
        "comparator": "==",
        "expected_value": "5.0 in",
        "numeric_value": 5.0,
        "unit": "in",
        "references": ["PLATE:lincoln-ne:2020:700-02"],
        "applicability": ["drainage"],
    },
]

LINCOLN_2026_ITEMS: list[dict[str, Any]] = [
    {
        "section_id": "CH3-3.04",
        "section_path": "Chapter 3 > Section 3.04",
        "doc_family": "standard_specifications",
        "doc_title": "City of Lincoln Standard Specifications (2026 Edition — Eff. Oct 1, 2026)",
        "page": 98,
        "title": "Arterial Street Concrete Pavement Thickness",
        "text": "Arterial concrete street pavements for bid openings on or after October 1, 2026 shall have a minimum slab thickness of 9.5 inches.",
        "subject": "Arterial PCC pavement slab thickness",
        "predicate": "lincoln_arterial_pcc_in",
        "comparator": ">=",
        "expected_value": "9.5 in",
        "numeric_value": 9.5,
        "unit": "in",
        "references": ["PLATE:lincoln-ne:2026:LSP-301"],
        "applicability": ["roadway", "arterial"],
        "highlight_signal": True,
        "comment_record": "Lincoln 2026 Summary of Changes: Increased arterial concrete slab minimum from 8.5 in to 9.5 in effective Oct 1, 2026.",
    },
    {
        "section_id": "CH5-5.02",
        "section_path": "Chapter 5 > Section 5.02 + Approved Special Provision LSP-2026-SP14",
        "doc_family": "special_provisions",
        "doc_title": "Lincoln 2026 Standard Specs + Approved Special Provision SP-14",
        "page": 154,
        "title": "Paving Concrete Slump & Special Provision Override",
        "text": "Slipform L-4000 concrete shall maintain maximum slump of 2.5 inches, EXCEPT where Approved Special Provision LSP-2026-SP14 governs congested utility/downtown boxouts allowing superplasticized slump up to 6.5 inches.",
        "subject": "Paving concrete maximum slump",
        "predicate": "paving_slump_max_in",
        "comparator": "<=",
        "expected_value": "2.5 in (6.5 in under SP-14 override)",
        "numeric_value": 2.5,
        "unit": "in",
        "exceptions": ["Approved Special Provision LSP-2026-SP14 permits <= 6.5 in slump in congested boxouts"],
        "references": ["SP:lincoln-ne:2026:LSP-2026-SP14"],
        "applicability": ["roadway", "paving"],
        "highlight_signal": True,
        "comment_record": "Authority Precedence Test: Approved Special Provision LSP-2026-SP14 explicitly amends and overrides Base Spec Ch. 5 §5.02.",
    },
    {
        "section_id": "CH4-4.11",
        "section_path": "Chapter 4 > Section 4.11",
        "doc_family": "standard_specifications",
        "doc_title": "City of Lincoln Standard Specifications (2026 Edition — Eff. Oct 1, 2026)",
        "page": 124,
        "title": "Pedestrian Curb Ramp Standard Plan Reference",
        "text": "Sidewalk curb ramps at street intersections shall be constructed in accordance with Lincoln Standard Plan LSP-315 (superseding retired 2020 LSP-312).",
        "subject": "Pedestrian curb ramp standard plan",
        "predicate": "lincoln_curb_ramp_plan_ref",
        "comparator": "==",
        "expected_value": "LSP-315",
        "numeric_value": None,
        "unit": None,
        "references": ["PLATE:lincoln-ne:2026:LSP-315"],
        "applicability": ["roadway", "ada"],
        "highlight_signal": True,
    },
    {
        "section_id": "CH7-7.06",
        "section_path": "Chapter 7 > Section 7.06",
        "doc_family": "standard_plates",
        "doc_title": "City of Lincoln Standard Plans (2026 Edition)",
        "page": 218,
        "title": "Storm Curb Inlet Frame & Hood (Lincoln Plan 700-02)",
        "text": "Install cast-iron curb inlet hood and throat frame per Lincoln Standard Plan 700-02 with 5.0-inch throat opening.",
        "subject": "Storm curb inlet throat opening",
        "predicate": "lincoln_inlet_throat_in",
        "comparator": "==",
        "expected_value": "5.0 in",
        "numeric_value": 5.0,
        "unit": "in",
        "references": ["PLATE:lincoln-ne:2026:700-02"],
        "applicability": ["drainage"],
    },
    {
        "section_id": "CH8-8.09",
        "section_path": "Chapter 8 > Section 8.09",
        "doc_family": "standard_specifications",
        "doc_title": "City of Lincoln Standard Specifications (2026 Edition — Eff. Oct 1, 2026)",
        "page": 246,
        "title": "ITS Conduit Tracer Wire Continuity Test",
        "text": "All 2026 arterial traffic signal interconnect conduits shall include #10 AWG copper-clad steel tracer wire tested end-to-end prior to paving acceptance.",
        "subject": "ITS conduit tracer wire continuity test",
        "predicate": "lincoln_tracer_wire_awg",
        "comparator": "<=",
        "expected_value": "10 AWG",
        "numeric_value": 10.0,
        "unit": "AWG",
        "references": [],
        "applicability": ["traffic_signals", "roadway"],
        "highlight_signal": True,
    },
]


def ensure_specgraph_corpus_pdf(corpus_id: str) -> Path | None:
    """Self-healing helper that regenerates a seed corpus PDF in `/tmp` if evicted."""
    sg_dir = settings.artifacts_dir / "specgraph"
    pdf_path = sg_dir / f"{corpus_id}.pdf"
    if pdf_path.exists():
        return pdf_path

    omaha_seal = "SEALED OFFICIAL COPY HELD AT: CITY OF OMAHA PUBLIC WORKS, 1819 FARNAM ST, SUITE 600, OMAHA, NE 68183."
    lincoln_seal = "LINCOLN LTU DISCLAIMER: ELECTRONIC DOWNLOADS ARE REPRODUCTIONS; SEALED OFFICIAL DOCUMENTS HELD BY CITY ENGINEER."
    lookup: dict[str, tuple[str, str, str, list[dict[str, Any]]]] = {
        "corpus-omaha-2020": ("City of Omaha, Nebraska", "2020", omaha_seal, OMAHA_2020_ITEMS),
        "corpus-omaha-2024": ("City of Omaha, Nebraska", "2024", omaha_seal, OMAHA_2024_ITEMS),
        "corpus-lincoln-2020": ("City of Lincoln, Nebraska", "2020", lincoln_seal, LINCOLN_2020_ITEMS),
        "corpus-lincoln-2026": ("City of Lincoln, Nebraska", "2026", lincoln_seal, LINCOLN_2026_ITEMS),
    }
    if corpus_id not in lookup:
        return None
    jur_name, ed, seal, items = lookup[corpus_id]
    _render_edition_pdf_and_pages(corpus_id, jur_name, ed, seal, items, sg_dir, render_pngs=False)
    return pdf_path if pdf_path.exists() else None


def ensure_specgraph_seed(target_db: Database | None = None, *, render_pngs: bool = False) -> None:
    """
    Idempotently seeds Omaha (2020 vs 2024) and Lincoln (2020 vs 2026 + SP-14) corpora,
    first-class StandardPlate entities, SHA-256 provenance PDFs/PNGs, and relational dependency edges.
    """
    store = target_db or db
    existing = store.fetch_one("SELECT id FROM sg_corpora WHERE id = 'corpus-omaha-2024'")
    if existing:
        return

    now = utc_now_iso()
    sg_dir = settings.artifacts_dir / "specgraph"

    omaha_seal = "SEALED OFFICIAL COPY HELD AT: CITY OF OMAHA PUBLIC WORKS, 1819 FARNAM ST, SUITE 600, OMAHA, NE 68183."
    lincoln_seal = "LINCOLN LTU DISCLAIMER: ELECTRONIC DOWNLOADS ARE REPRODUCTIONS; SEALED OFFICIAL DOCUMENTS HELD BY CITY ENGINEER."

    corpora_defs = [
        (
            "corpus-omaha-2020", "omaha-ne", "City of Omaha, Nebraska", "2020",
            "municipal_specification", "2020-04-01", "2024-06-30",
            "https://publicworks.cityofomaha.org/wp-content/uploads/2024/09/2020-Standard-Specifications-for-Construction_ARCHIVE.pdf",
            omaha_seal, OMAHA_2020_ITEMS,
        ),
        (
            "corpus-omaha-2024", "omaha-ne", "City of Omaha, Nebraska", "2024",
            "municipal_specification", "2024-07-01", None,
            "https://publicworks.cityofomaha.org/wp-content/uploads/2024/09/2024-Standard-Specification-for-Public-Works-Construction-2.pdf",
            omaha_seal, OMAHA_2024_ITEMS,
        ),
        (
            "corpus-lincoln-2020", "lincoln-ne", "City of Lincoln, Nebraska", "2020",
            "municipal_specification", "2020-05-01", "2026-09-30",
            "https://www.lincoln.ne.gov/City/Departments/LTU/Transportation/Standards/Standard-Specs",
            lincoln_seal, LINCOLN_2020_ITEMS,
        ),
        (
            "corpus-lincoln-2026", "lincoln-ne", "City of Lincoln, Nebraska", "2026",
            "municipal_specification", "2026-10-01", None,
            "https://www.lincoln.ne.gov/City/Departments/LTU/Transportation/Standards/Standard-Specs",
            lincoln_seal, LINCOLN_2026_ITEMS,
        ),
    ]

    req_rows: list[tuple[Any, ...]] = []
    for c_id, jur, jur_name, ed, tier, eff_from, eff_to, url, seal, items in corpora_defs:
        _, sha256_hex, img_map = _render_edition_pdf_and_pages(
            c_id, jur_name, ed, seal, items, sg_dir, render_pngs=render_pngs
        )
        with store.session() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO sg_corpora
                (id, jurisdiction, jurisdiction_name, edition, authority_tier, effective_from, effective_to, source_url, source_sha256, document_families_json, seal_disclaimer, pages_processed, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    c_id, jur, jur_name, ed, tier, eff_from, eff_to, url, sha256_hex,
                    dumps_json(["standard_specifications", "standard_plates", "special_provisions"]),
                    seal, len(items), now,
                ),
            )

        for item in items:
            # Composite identity: (jurisdiction, edition, document_family, section_id)
            node_id = f"REQ:{jur}:{ed}:{item['doc_family']}:{item['section_id']}"
            bbox = {"x0": 0.08, "y0": 0.20, "x1": 0.92, "y1": 0.50}
            emb = compute_dense_embedding(f"{item['title']} {item['subject']} {item['text']}")
            req_rows.append(
                (
                    node_id, c_id, jur, jur_name, item["doc_family"], item["doc_title"], ed,
                    eff_from, eff_to, url, sha256_hex, int(item["page"]), dumps_json(bbox),
                    item["section_path"], item["section_id"], item["title"], item["text"],
                    item["subject"], item["predicate"], item.get("comparator"),
                    item.get("expected_value"), item.get("numeric_value"), item.get("unit"),
                    dumps_json(item.get("conditions", [])),
                    dumps_json(item.get("exceptions", [])),
                    dumps_json(item.get("references", [])),
                    item.get("strength", "SHALL"),
                    dumps_json(item.get("applicability", [])),
                    float(item.get("extraction_confidence", 0.96)),
                    "verified",
                    img_map.get(item["section_id"]),
                    dumps_json(emb),
                )
            )

    store.execute_many(
        """
        INSERT OR REPLACE INTO sg_requirements
        (id, corpus_id, jurisdiction, authority, document_family, document_title, document_version, effective_from, effective_to, source_url, source_sha256, page, bbox_json, section_path, section_id, title, requirement_text, subject, predicate, comparator, expected_value, numeric_value, unit, conditions_json, exceptions_json, references_json, normative_strength, applicability_json, extraction_confidence, reviewer_status, image_path, embedding_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        req_rows,
    )

    # First-class StandardPlate entities (demonstrating composite identity across Omaha vs Lincoln!)
    plates = [
        ("PLATE:omaha-ne:2020:700-23", "corpus-omaha-2020", "omaha-ne", "700-23", "Sanitary Sewer Service Saddle Tap (Obsolete 2020 ID)", "sanitary_sewer", "2020", "2020-04-01", [{"dim": "6.0 in", "label": "granite bedding"}], ["4\" or 6\" PVC saddle tap", "Retired in 2024 renumbering"]),
        ("PLATE:omaha-ne:2024:700-02", "corpus-omaha-2024", "omaha-ne", "700-02", "Sanitary Sewer Service Saddle Tap (Current 2024 ID)", "sanitary_sewer", "2024", "2024-07-01", [{"dim": "6.0 in", "label": "Class I crushed rock bedding"}], ["Stainless steel band saddle", "Replaces 2020 Plate 700-23"]),
        ("PLATE:omaha-ne:2020:700-19", "corpus-omaha-2020", "omaha-ne", "700-19", "External Sanitary Manhole Drop (Withdrawn)", "sanitary_sewer", "2020", "2020-04-01", [{"dim": "24.0 in", "label": "drop threshold"}], ["Withdrawn in 2024 plate package"]),
        ("PLATE:omaha-ne:2020:104-R1", "corpus-omaha-2020", "omaha-ne", "104-R1", "Polymer Detectable Warning Curb Ramp Tile", "ada", "2020", "2020-04-01", [{"dim": "20.0 in", "label": "panel depth"}], ["Polymer composite surface"]),
        ("PLATE:omaha-ne:2024:104-R3", "corpus-omaha-2024", "omaha-ne", "104-R3", "Cast-Iron Detectable Warning Curb Ramp Panel", "ada", "2024", "2024-07-01", [{"dim": "24.0 in", "label": "minimum panel depth"}], ["Unpainted cast-iron snowplow-resistant"]),
        ("PLATE:omaha-ne:2024:501-A", "corpus-omaha-2024", "omaha-ne", "501-A", "Arterial Doweled PCC Jointing Geometry", "roadway", "2024", "2024-07-01", [{"dim": "9.0 in", "label": "min arterial slab"}], ["1.25\" smooth epoxy dowels @ 12\" O.C."]),
        ("PLATE:lincoln-ne:2020:LSP-312", "corpus-lincoln-2020", "lincoln-ne", "LSP-312", "Lincoln Perpendicular Curb Ramp (2020)", "ada", "2020", "2020-05-01", [{"dim": "4.0 ft", "label": "landing"}], ["Superseded by 2026 LSP-315"]),
        ("PLATE:lincoln-ne:2026:LSP-315", "corpus-lincoln-2026", "lincoln-ne", "LSP-315", "Lincoln PROWAG Curb Ramp (2026)", "ada", "2026", "2026-10-01", [{"dim": "5.0 ft", "label": "turning space"}], ["Effective Oct 1, 2026"]),
        ("PLATE:lincoln-ne:2026:700-02", "corpus-lincoln-2026", "lincoln-ne", "700-02", "Lincoln Storm Curb Inlet Throat Frame (NOT Sewer Tap!)", "drainage", "2026", "2026-10-01", [{"dim": "5.0 in", "label": "throat opening"}], ["Cross-jurisdiction plate ID collision control"]),
    ]

    plate_rows = [
        (
            pid, cid, jur, pl_code, title, disc, ed, eff, 1, "[1]",
            dumps_json([pl_code, title]), dumps_json(dims), dumps_json(calls), "[]",
            dumps_json({"x0": 0.10, "y0": 0.22, "x1": 0.90, "y1": 0.56}), None,
        )
        for pid, cid, jur, pl_code, title, disc, ed, eff, dims, calls in plates
    ]
    store.execute_many(
        """
        INSERT OR REPLACE INTO sg_standard_plates
        (id, corpus_id, jurisdiction, plate_id, title, discipline, edition, effective_from, sheet_count, source_pages_json, text_entities_json, dimensions_json, callouts_json, references_json, bbox_json, image_path)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        plate_rows,
    )

    # Relational Dependency & Precedence Graph Edges (used to compute real non-hardcoded impact counts!)
    edges = [
        # Omaha Plate 700-23 -> 700-02 blast radius (3 requirement nodes, 2 automated checks, 1 spec template!)
        ("edge-01", "omaha-ne", "REQ:omaha-ne:2020:standard_specifications:701.04", "REQUIREMENT", "REFERENCES", "PLATE:omaha-ne:2020:700-23", "STANDARD_PLATE", "2020", {}),
        ("edge-02", "omaha-ne", "REQ:omaha-ne:2020:standard_specifications:701.08", "REQUIREMENT", "REFERENCES", "PLATE:omaha-ne:2020:700-23", "STANDARD_PLATE", "2020", {}),
        ("edge-03", "omaha-ne", "REQ:omaha-ne:2020:standard_specifications:703.02-ABANDON", "REQUIREMENT", "REFERENCES", "PLATE:omaha-ne:2020:700-23", "STANDARD_PLATE", "2020", {"note": "Service tap abandonment plug detail"}),
        ("edge-04", "omaha-ne", "PLATE:omaha-ne:2024:700-02", "STANDARD_PLATE", "SUPERSEDES", "PLATE:omaha-ne:2020:700-23", "STANDARD_PLATE", "2020->2024", {}),
        ("edge-05", "omaha-ne", "CHK:OMAHA-SAN-TAP-01", "CHECK", "DEPENDS_ON", "REQ:omaha-ne:2024:standard_specifications:701.04", "REQUIREMENT", "2024", {"check_title": "Sanitary Saddle Tap Plate Verification"}),
        ("edge-06", "omaha-ne", "CHK:OMAHA-SAN-BED-02", "CHECK", "DEPENDS_ON", "REQ:omaha-ne:2024:standard_specifications:701.08", "REQUIREMENT", "2024", {"check_title": "Sanitary Lateral Class I Bedding Check"}),
        ("edge-07", "omaha-ne", "TPL:OMAHA-SEWER-SPECIAL-PROV-V2", "SPEC_TEMPLATE", "DEPENDS_ON", "PLATE:omaha-ne:2020:700-23", "STANDARD_PLATE", "2020", {"template_title": "City Sanitary Tap Boilerplate Note #4"}),

        # Direct links from SpecGraph rules to our live EvidenceComplete checks & Omaha projects!
        ("edge-08", "omaha-ne", "CHK:OMAHA-PV-001", "CHECK", "DEPENDS_ON", "REQ:omaha-ne:2024:standard_specifications:501.03", "REQUIREMENT", "2024", {"sheet": "C-201", "check_title": "Arterial PCC Slab Thickness >= 9.0\""}),
        ("edge-09", "omaha-ne", "CHK:OMAHA-PV-002", "CHECK", "DEPENDS_ON", "REQ:omaha-ne:2024:standard_specifications:301.02", "REQUIREMENT", "2024", {"sheet": "C-201", "check_title": "Crushed Aggregate Base >= 6.0\""}),
        ("edge-10", "omaha-ne", "CHK:OMAHA-PV-003", "CHECK", "DEPENDS_ON", "REQ:omaha-ne:2024:standard_specifications:501.04", "REQUIREMENT", "2024", {"sheet": "C-201", "check_title": "PCC 28-Day Strength >= 4000 psi"}),
        ("edge-11", "omaha-ne", "CHK:OMAHA-ADA-004", "CHECK", "DEPENDS_ON", "REQ:omaha-ne:2024:standard_plates:PLATE-104", "REQUIREMENT", "2024", {"sheet": "C-301", "check_title": "Cast-Iron Detectable Warning Plate 104-R3"}),
        ("edge-12", "omaha-ne", "CHK:OMAHA-DR-001", "CHECK", "DEPENDS_ON", "REQ:omaha-ne:2024:standard_specifications:SW-402.1", "REQUIREMENT", "2024", {"sheet": "C-401", "check_title": "Minimum Public Storm Pipe >= 15.0\""}),
        ("edge-13", "omaha-ne", "CHK:OMAHA-GN-003", "CHECK", "DEPENDS_ON", "REQ:omaha-ne:2024:standard_specifications:601.02", "REQUIREMENT", "2024", {"sheet": "G-001", "check_title": "FHWA MUTCD 11th Ed Rev 1 Compliance"}),
        ("edge-14", "omaha-ne", "CHK:OMAHA-GT-002", "CHECK", "DEPENDS_ON", "REQ:omaha-ne:2024:standard_specifications:205.04", "REQUIREMENT", "2024", {"sheet": "C-201 / GEO-101", "check_title": "Expansive Clay PI>18 12\" Stabilization"}),
        ("edge-15", "omaha-ne", "proj-omaha-mutated", "PROJECT", "GOVERNED_BY", "corpus-omaha-2024", "STANDARD_EDITION", "2024", {}),
        ("edge-16", "omaha-ne", "proj-omaha-compliant", "PROJECT", "GOVERNED_BY", "corpus-omaha-2024", "STANDARD_EDITION", "2024", {}),
        ("edge-17", "omaha-ne", "corpus-omaha-2024", "STANDARD_EDITION", "SUPERSEDES", "corpus-omaha-2020", "STANDARD_EDITION", "2020->2024", {}),

        # Lincoln Precedence & Checks
        ("edge-18", "lincoln-ne", "SP:lincoln-ne:2026:LSP-2026-SP14", "SPECIAL_PROVISION", "OVERRIDES", "REQ:lincoln-ne:2026:special_provisions:CH5-5.02", "REQUIREMENT", "2026", {"precedence": "Contract Special Provision overrides Base Municipal Spec"}),
        ("edge-19", "lincoln-ne", "CHK:LINCOLN-PV-304", "CHECK", "DEPENDS_ON", "REQ:lincoln-ne:2026:standard_specifications:CH3-3.04", "REQUIREMENT", "2026", {"sheet": "C-201", "check_title": "Lincoln 2026 Arterial Slab >= 9.5\""}),
        ("edge-20", "lincoln-ne", "CHK:LINCOLN-ADA-315", "CHECK", "DEPENDS_ON", "REQ:lincoln-ne:2026:standard_specifications:CH4-4.11", "REQUIREMENT", "2026", {"sheet": "C-301", "check_title": "Lincoln Standard Plan LSP-315 Ramp"}),
        ("edge-21", "lincoln-ne", "corpus-lincoln-2026", "STANDARD_EDITION", "SUPERSEDES", "corpus-lincoln-2020", "STANDARD_EDITION", "2020->2026", {}),
    ]

    store.execute_many(
        """
        INSERT OR REPLACE INTO sg_graph_edges
        (id, jurisdiction, source_node_id, source_kind, relation, target_node_id, target_kind, edition_context, metadata_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (eid, j, s_id, s_k, rel, t_id, t_k, ctx, dumps_json(meta))
            for eid, j, s_id, s_k, rel, t_id, t_k, ctx, meta in edges
        ],
    )
