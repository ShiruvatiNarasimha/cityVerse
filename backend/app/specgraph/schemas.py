from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import BoundingBox

ChangeTaxonomy = Literal[
    "UNCHANGED",
    "WORDING_ONLY",
    "THRESHOLD_CHANGED",
    "SCOPE_CHANGED",
    "EXCEPTION_ADDED",
    "EXCEPTION_REMOVED",
    "REFERENCE_RETARGETED",
    "REFERENCE_DELETED",
    "NEW_REQUIREMENT",
    "REMOVED_REQUIREMENT",
    "PLATE_GEOMETRY_CHANGED",
    "AMBIGUOUS",
]

NormativeStrength = Literal["SHALL", "MUST", "SHOULD", "MAY"]

GraphRelation = Literal[
    "REFERENCES",
    "AMENDED_BY",
    "SUPERSEDES",
    "CONFLICTS_WITH",
    "DEPENDS_ON",
    "GOVERNED_BY",
    "OVERRIDES",
    "INCORPORATES",
]

ReviewerChangeRuling = Literal[
    "CONFIRMED_MIGRATION",
    "MAPPED_MANUALLY",
    "REJECTED_NOT_EQUIVALENT",
    "NEEDS_SME",
]


class SGStrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SGRequirementNode(BaseModel):
    """Composite-keyed versioned requirement node: (jurisdiction, edition, document_family, section_id)."""

    id: str
    corpus_id: str
    jurisdiction: str
    authority: str
    document_family: str
    document_title: str
    document_version: str
    effective_from: str
    effective_to: str | None = None
    source_url: str
    source_sha256: str
    page: int
    bbox: BoundingBox
    section_path: str
    section_id: str
    title: str
    requirement_text: str
    subject: str
    predicate: str
    comparator: str | None = None
    expected_value: str | None = None
    numeric_value: float | None = None
    unit: str | None = None
    conditions: list[str] = Field(default_factory=list)
    exceptions: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    normative_strength: NormativeStrength = "SHALL"
    applicability: list[str] = Field(default_factory=list)
    extraction_confidence: float = 0.96
    reviewer_status: str = "verified"
    image_path: str | None = None


class SGStandardPlateNode(BaseModel):
    """First-class Standard Plate entity (never treated as an untyped PDF page)."""

    id: str
    corpus_id: str
    jurisdiction: str
    plate_id: str
    title: str
    discipline: str
    edition: str
    effective_from: str
    sheet_count: int = 1
    source_pages: list[int] = Field(default_factory=lambda: [1])
    text_entities: list[str] = Field(default_factory=list)
    dimensions: list[dict[str, Any]] = Field(default_factory=list)
    callouts: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    bbox: BoundingBox
    image_path: str | None = None


class SGGraphEdge(BaseModel):
    id: str
    jurisdiction: str
    source_node_id: str
    source_kind: str
    relation: GraphRelation
    target_node_id: str
    target_kind: str
    edition_context: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class SGCreateCorpusRequest(SGStrictModel):
    jurisdiction: str
    jurisdiction_name: str
    edition: str
    authority_tier: str = "municipal_specification"
    effective_from: str = "2026-01-01"
    source_url: str = "https://uploaded.local/corpus"
    document_families: list[str] = Field(
        default_factory=lambda: ["standard_specifications", "standard_plates"]
    )


class SGCompareEditionsRequest(SGStrictModel):
    jurisdiction: str = "omaha-ne"
    from_edition: str = "2020"
    to_edition: str = "2024"
    document_families: list[str] = Field(
        default_factory=lambda: [
            "standard_specifications",
            "standard_plates",
            "special_provisions",
        ]
    )
    use_scaledown_live: bool = True


class SGReviewChangeRequest(SGStrictModel):
    ruling: ReviewerChangeRuling
    manual_target_id: str | None = None
    notes: str = ""


class SGProjectRegressionRequest(SGStrictModel):
    diff_run_id: str | None = None


class SGCostTelemetry(BaseModel):
    pages_processed: int
    llm_tokens: int
    compressed_tokens: int
    vision_pages: int
    embedding_count: int
    reranking_count: int
    estimated_cost_usd: float
    cost_per_changed_requirement_usd: float
    ingestion_latency_ms: float
    query_p50_ms: float
    query_p95_ms: float


class SGBaselineEvalMetrics(BaseModel):
    system_id: str
    system_label: str
    purpose: str
    pairs_evaluated: int
    recall_at_5: float
    recall_at_10: float
    mrr: float
    ndcg_at_10: float
    macro_f1: float
    material_change_recall: float
    hard_negative_false_alert_rate: float
    stale_ref_precision: float
    stale_ref_recall: float
    stale_ref_fnr: float
    field_exact_match: float
    numeric_accuracy: float
    unit_accuracy: float
    reference_id_accuracy: float
    source_grounding_accuracy: float
    brier_score: float
    calibration_ece: float
    abstention_rate: float
    median_reviewer_seconds_saved: float


class SGJurisdictionTransferSummary(BaseModel):
    jurisdiction: str
    edition_pair: str
    pairs_count: int
    alignment_recall_at_5: float
    material_change_recall: float
    stale_ref_recall: float
    macro_f1: float


class SGEvalRunResponse(BaseModel):
    eval_id: str
    suite: str
    created_at: datetime
    hypothesis: str
    engineering_targets: dict[str, dict[str, Any]]
    baselines: list[SGBaselineEvalMetrics]
    jurisdiction_transfer: list[SGJurisdictionTransferSummary]
    hard_negative_breakdown: list[dict[str, Any]]
    sample_pairs: list[dict[str, Any]]
    artifacts_dir: str
