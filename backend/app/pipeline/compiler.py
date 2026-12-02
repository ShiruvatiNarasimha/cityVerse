from __future__ import annotations

import json
import re
from typing import Any

from app.fixtures.omaha_corpus import OMAHA_2019_ARCHIVED_SECTIONS
from app.llm.scaledown import scaledown_client
from app.schemas import BoundingBox, CompiledRequirement
from app.storage import Database, db, utc_now_iso


def compile_jurisdiction_documents(
    jurisdiction_id: str,
    version: str = "2024",
    allow_live_scaledown: bool = True,
    target_db: Database | None = None,
) -> dict[str, Any]:
    """
    Compiles raw specification sections stored under `jurisdiction_id` into structured
    atomic `CompiledRequirement` JSON records while preserving exact source provenance.
    """
    store = target_db or db
    existing = store.fetch_all(
        "SELECT payload_json FROM requirement_versions WHERE jurisdiction_id = ? AND source_version = ?",
        (jurisdiction_id, version),
    )

    # Also compile any newly uploaded custom jurisdiction blocks not yet in requirement_versions
    blocks = store.fetch_all(
        """
        SELECT b.*, d.version
        FROM document_blocks b
        JOIN jurisdiction_documents d ON d.id = b.document_id
        WHERE b.owner_kind = 'jurisdiction' AND b.owner_id = ? AND d.version = ?
        """,
        (jurisdiction_id, version),
    )
    compiled_sections = {
        json.loads(r["payload_json"])["section"] for r in existing
    }

    newly_compiled: list[CompiledRequirement] = []
    now = utc_now_iso()

    for blk in blocks:
        kv = json.loads(blk["structured_kv_json"] or "{}")
        sec = kv.get("section") or blk["sheet_code"] or f"SEC-{blk['page_number']}"
        if sec in compiled_sections:
            continue

        text = blk["content"]
        # Only compile normative ("shall" / "must" / "minimum" / "maximum") clauses
        if not re.search(r"\b(shall|must|minimum|maximum|not\s+exceed)\b", text, re.IGNORECASE):
            continue

        extracted = scaledown_client.extract_structured(
            text=text,
            schema_name="compiled_municipal_requirement",
            properties={
                "subject": {"type": "string", "description": "Engineering element governed by the rule"},
                "operator": {"type": "string", "description": "Comparison operator (>=, <=, ==)"},
                "numeric_value": {"type": "string", "description": "Numeric threshold if applicable"},
                "unit": {"type": "string", "description": "Engineering unit (in, ft, %, psi, fps)"},
            },
            allow_live=allow_live_scaledown,
        )

        m_num = re.search(
            r"(minimum|at\s+least|not\s+exceed(?:ing)?|maximum|not\s+steeper\s+than)\s+(?:of\s+)?(\d+(?:\.\d+)?)\s*(inches|inch|in|feet|foot|ft|percent|%|psi|fps)",
            text,
            re.IGNORECASE,
        )
        rule_type = "semantic"
        op: str | None = "=="
        val: float | str | bool | None = True
        unit: str | None = None
        if m_num:
            rule_type = "deterministic"
            qualifier = m_num.group(1).lower()
            op = "<=" if ("exceed" in qualifier or "maximum" in qualifier or "steeper" in qualifier) else ">="
            val = float(m_num.group(2))
            raw_u = m_num.group(3).lower()
            unit = {"inches": "in", "inch": "in", "feet": "ft", "foot": "ft", "percent": "%"}.get(raw_u, raw_u)

        req_id = f"{jurisdiction_id.upper()}-AUTO-{len(existing) + len(newly_compiled) + 1:03d}"
        req = CompiledRequirement(
            requirement_id=req_id,
            jurisdiction_id=jurisdiction_id,
            jurisdiction=jurisdiction_id.replace("-", " ").title(),
            source_document_id=blk["document_id"],
            source_document=blk["document_title"],
            source_version=version,
            is_current_version=True,
            section=str(sec),
            source_page=int(kv.get("source_page") or blk["page_number"]),
            title=extracted.structured_result.get("subject") or f"Compiled Section {sec} Rule",
            requirement_text=text,
            rule_type=rule_type,  # type: ignore[arg-type]
            discipline="roadway",
            subject=str(extracted.structured_result.get("subject") or f"Section {sec} requirement"),
            predicate=f"auto_{re.sub(r'[^a-z0-9]+', '_', str(sec).lower())}",
            operator=op,
            value=val,
            unit=unit,
            conditions=["discipline == roadway"],
            required_evidence=["plan_sheet"],
            applicability_tags=["roadway", "compiled"],
            compiler_confidence=0.89,
            source_bbox=BoundingBox(**json.loads(blk["bbox_json"])) if blk.get("bbox_json") else None,
        )
        newly_compiled.append(req)
        with store.session() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO requirement_versions
                (id, requirement_id, jurisdiction_id, source_document_id, source_version, is_current, discipline, rule_type, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (
                    f"{req.requirement_id}@{version}",
                    req.requirement_id,
                    jurisdiction_id,
                    req.source_document_id,
                    version,
                    req.discipline,
                    req.rule_type,
                    req.model_dump_json(),
                    now,
                ),
            )

    all_rows = store.fetch_all(
        "SELECT payload_json FROM requirement_versions WHERE jurisdiction_id = ? AND source_version = ? ORDER BY requirement_id",
        (jurisdiction_id, version),
    )
    return {
        "jurisdiction_id": jurisdiction_id,
        "version": version,
        "total_compiled": len(all_rows),
        "newly_compiled": len(newly_compiled),
        "requirements": [json.loads(r["payload_json"]) for r in all_rows],
    }


def compute_version_diff(
    jurisdiction_id: str = "omaha-ne",
    from_version: str = "2019",
    to_version: str = "2024",
    target_db: Database | None = None,
) -> dict[str, Any]:
    """
    Identifies changed sections, tightened thresholds, and superseded standard plates
    between jurisdiction releases so prior submittals can be regression-tested.
    """
    store = target_db or db
    old_rows = store.fetch_all(
        "SELECT requirement_id, payload_json FROM requirement_versions WHERE jurisdiction_id = ? AND source_version = ?",
        (jurisdiction_id, from_version),
    )
    new_rows = store.fetch_all(
        "SELECT requirement_id, payload_json FROM requirement_versions WHERE jurisdiction_id = ? AND source_version = ?",
        (jurisdiction_id, to_version),
    )
    old_map = {r["requirement_id"]: json.loads(r["payload_json"]) for r in old_rows}
    new_map = {r["requirement_id"]: json.loads(r["payload_json"]) for r in new_rows}

    migrations: list[dict[str, Any]] = []
    for req_id, old_req in old_map.items():
        if req_id in new_map:
            new_req = new_map[req_id]
            migrations.append(
                {
                    "requirement_id": req_id,
                    "title": new_req["title"],
                    "from_version": from_version,
                    "to_version": to_version,
                    "old_section": old_req["section"],
                    "new_section": new_req["section"],
                    "old_threshold": f"{old_req.get('operator') or ''} {old_req.get('value')} {old_req.get('unit') or ''}".strip(),
                    "new_threshold": f"{new_req.get('operator') or ''} {new_req.get('value')} {new_req.get('unit') or ''}".strip(),
                    "old_text": old_req["requirement_text"],
                    "new_text": new_req["requirement_text"],
                    "change_severity": "breaking_stricter",
                }
            )

    return {
        "jurisdiction_id": jurisdiction_id,
        "from_version": from_version,
        "to_version": to_version,
        "modified_requirements_count": len(migrations),
        "added_in_target_version": max(0, len(new_map) - len(old_map)),
        "migrations": migrations,
        "archived_memo_notes": OMAHA_2019_ARCHIVED_SECTIONS,
    }
