from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config import ensure_writable_dir, settings

_DB_LOCK = threading.RLock()


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS jurisdictions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    state TEXT NOT NULL,
    current_version TEXT NOT NULL,
    available_versions_json TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jurisdiction_documents (
    id TEXT PRIMARY KEY,
    jurisdiction_id TEXT NOT NULL,
    title TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    version TEXT NOT NULL,
    is_current INTEGER NOT NULL DEFAULT 1,
    page_count INTEGER NOT NULL DEFAULT 1,
    pdf_path TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (jurisdiction_id) REFERENCES jurisdictions(id)
);

CREATE TABLE IF NOT EXISTS project_records (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    jurisdiction_id TEXT NOT NULL,
    target_spec_version TEXT NOT NULL,
    review_stage TEXT NOT NULL,
    discipline TEXT NOT NULL,
    road_class TEXT NOT NULL,
    design_speed_mph INTEGER NOT NULL,
    has_ada_ramps INTEGER NOT NULL DEFAULT 1,
    has_storm_drainage INTEGER NOT NULL DEFAULT 1,
    variant_label TEXT NOT NULL DEFAULT 'custom',
    injected_mutations_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_documents (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    title TEXT NOT NULL,
    doc_category TEXT NOT NULL,
    sheet_code TEXT,
    revision TEXT NOT NULL DEFAULT 'Rev 0',
    page_count INTEGER NOT NULL DEFAULT 1,
    pdf_path TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES project_records(id)
);

CREATE TABLE IF NOT EXISTS document_pages (
    id TEXT PRIMARY KEY,
    owner_kind TEXT NOT NULL,
    document_id TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    sheet_code TEXT,
    sheet_title TEXT,
    image_path TEXT,
    visual_summary TEXT NOT NULL DEFAULT '',
    width REAL NOT NULL DEFAULT 792.0,
    height REAL NOT NULL DEFAULT 612.0,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS document_blocks (
    id TEXT PRIMARY KEY,
    owner_kind TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    document_title TEXT NOT NULL,
    sheet_code TEXT,
    page_number INTEGER NOT NULL,
    modality TEXT NOT NULL,
    heading_path TEXT NOT NULL,
    content TEXT NOT NULL,
    structured_kv_json TEXT NOT NULL DEFAULT '{}',
    bbox_json TEXT,
    embedding_json TEXT
);

CREATE TABLE IF NOT EXISTS requirement_versions (
    id TEXT PRIMARY KEY,
    requirement_id TEXT NOT NULL,
    jurisdiction_id TEXT NOT NULL,
    source_document_id TEXT NOT NULL,
    source_version TEXT NOT NULL,
    is_current INTEGER NOT NULL DEFAULT 1,
    discipline TEXT NOT NULL,
    rule_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    pipeline_mode TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES project_records(id)
);

CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY,
    review_id TEXT NOT NULL,
    requirement_id TEXT NOT NULL,
    verdict TEXT NOT NULL,
    confidence REAL NOT NULL,
    payload_json TEXT NOT NULL,
    trace_json TEXT NOT NULL,
    FOREIGN KEY (review_id) REFERENCES reviews(id)
);

CREATE TABLE IF NOT EXISTS citations (
    id TEXT PRIMARY KEY,
    review_id TEXT NOT NULL,
    finding_id TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    document_id TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    FOREIGN KEY (review_id) REFERENCES reviews(id),
    FOREIGN KEY (finding_id) REFERENCES findings(id)
);

CREATE TABLE IF NOT EXISTS reviewer_feedback (
    id TEXT PRIMARY KEY,
    review_id TEXT NOT NULL,
    finding_id TEXT NOT NULL,
    requirement_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason TEXT NOT NULL,
    failure_category TEXT NOT NULL,
    promoted_to_eval_case INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_cases (
    id TEXT PRIMARY KEY,
    suite TEXT NOT NULL,
    mutation_family TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_runs (
    id TEXT PRIMARY KEY,
    suite TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- ── SpecGraph Regression Lab (Municipal Standards CI) Tables ─────────────────

CREATE TABLE IF NOT EXISTS sg_corpora (
    id TEXT PRIMARY KEY,
    jurisdiction TEXT NOT NULL,
    jurisdiction_name TEXT NOT NULL,
    edition TEXT NOT NULL,
    authority_tier TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    source_url TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    document_families_json TEXT NOT NULL,
    seal_disclaimer TEXT NOT NULL DEFAULT '',
    pages_processed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sg_requirements (
    id TEXT PRIMARY KEY,
    corpus_id TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    authority TEXT NOT NULL,
    document_family TEXT NOT NULL,
    document_title TEXT NOT NULL,
    document_version TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    source_url TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    page INTEGER NOT NULL,
    bbox_json TEXT NOT NULL,
    section_path TEXT NOT NULL,
    section_id TEXT NOT NULL,
    title TEXT NOT NULL,
    requirement_text TEXT NOT NULL,
    subject TEXT NOT NULL,
    predicate TEXT NOT NULL,
    comparator TEXT,
    expected_value TEXT,
    numeric_value REAL,
    unit TEXT,
    conditions_json TEXT NOT NULL DEFAULT '[]',
    exceptions_json TEXT NOT NULL DEFAULT '[]',
    references_json TEXT NOT NULL DEFAULT '[]',
    normative_strength TEXT NOT NULL DEFAULT 'SHALL',
    applicability_json TEXT NOT NULL DEFAULT '[]',
    extraction_confidence REAL NOT NULL DEFAULT 0.96,
    reviewer_status TEXT NOT NULL DEFAULT 'verified',
    image_path TEXT,
    embedding_json TEXT NOT NULL,
    FOREIGN KEY (corpus_id) REFERENCES sg_corpora(id)
);

CREATE TABLE IF NOT EXISTS sg_standard_plates (
    id TEXT PRIMARY KEY,
    corpus_id TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    plate_id TEXT NOT NULL,
    title TEXT NOT NULL,
    discipline TEXT NOT NULL,
    edition TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    sheet_count INTEGER NOT NULL DEFAULT 1,
    source_pages_json TEXT NOT NULL DEFAULT '[1]',
    text_entities_json TEXT NOT NULL DEFAULT '[]',
    dimensions_json TEXT NOT NULL DEFAULT '[]',
    callouts_json TEXT NOT NULL DEFAULT '[]',
    references_json TEXT NOT NULL DEFAULT '[]',
    bbox_json TEXT NOT NULL,
    image_path TEXT,
    FOREIGN KEY (corpus_id) REFERENCES sg_corpora(id)
);

CREATE TABLE IF NOT EXISTS sg_graph_edges (
    id TEXT PRIMARY KEY,
    jurisdiction TEXT NOT NULL,
    source_node_id TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    relation TEXT NOT NULL,
    target_node_id TEXT NOT NULL,
    target_kind TEXT NOT NULL,
    edition_context TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS sg_diff_runs (
    id TEXT PRIMARY KEY,
    jurisdiction TEXT NOT NULL,
    from_edition TEXT NOT NULL,
    to_edition TEXT NOT NULL,
    from_hash TEXT NOT NULL,
    to_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    cost_telemetry_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sg_change_events (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    domain TEXT NOT NULL,
    change_type TEXT NOT NULL,
    material INTEGER NOT NULL DEFAULT 1,
    decision TEXT NOT NULL,
    confidence REAL NOT NULL,
    old_req_json TEXT,
    new_req_json TEXT,
    structured_diff_json TEXT NOT NULL,
    impact_json TEXT NOT NULL,
    precedence_chain_json TEXT NOT NULL,
    review_state TEXT NOT NULL DEFAULT 'unreviewed',
    reviewer_ruling TEXT,
    reviewer_notes TEXT,
    superseded_by_id TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES sg_diff_runs(id)
);

CREATE TABLE IF NOT EXISTS sg_project_regressions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    diff_run_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sg_eval_runs (
    id TEXT PRIMARY KEY,
    suite TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class Database:
    def __init__(self, db_path: Path | None = None, *, lazy: bool = False) -> None:
        self._explicit_db_path = db_path
        self._initialized = False
        if not lazy:
            self._ensure_initialized()

    @property
    def db_path(self) -> Path:
        return self._explicit_db_path or settings.db_path

    @db_path.setter
    def db_path(self, value: Path) -> None:
        self._explicit_db_path = value
        self._initialized = False

    def _connect(self) -> sqlite3.Connection:
        target_parent = ensure_writable_dir(self.db_path.parent, "data")
        if target_parent != self.db_path.parent:
            self._explicit_db_path = target_parent / self.db_path.name
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        sync_mode = "OFF" if settings.is_serverless else "NORMAL"
        conn.execute(f"PRAGMA synchronous = {sync_mode};")
        return conn

    def _ensure_initialized(self) -> None:
        if self._initialized and self.db_path.exists():
            return
        with _DB_LOCK:
            if self._initialized and self.db_path.exists():
                return
            self._init_schema()
            self._initialized = True

    def _init_schema(self) -> None:
        with _DB_LOCK:
            conn = self._connect()
            try:
                journal = "DELETE" if settings.is_serverless else "WAL"
                try:
                    conn.execute(f"PRAGMA journal_mode = {journal};")
                except sqlite3.OperationalError:
                    conn.execute("PRAGMA journal_mode = MEMORY;")
                conn.executescript(SCHEMA_SQL)
                conn.commit()
                self._initialized = True
            finally:
                conn.close()

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        self._ensure_initialized()
        with _DB_LOCK:
            conn = self._connect()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def execute_many(self, sql: str, rows: list[tuple[Any, ...]]) -> None:
        with self.session() as conn:
            conn.executemany(sql, rows)

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.session() as conn:
            cur = conn.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.session() as conn:
            cur = conn.execute(sql, params)
            row = cur.fetchone()
            return dict(row) if row else None


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def dumps_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


db = Database(lazy=True)
