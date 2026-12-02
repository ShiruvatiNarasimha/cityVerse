from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

RuleType = Literal["deterministic", "semantic", "judgment_required"]
VerdictState = Literal[
    "SUPPORTED_PASS",
    "SUPPORTED_FAIL",
    "INSUFFICIENT_EVIDENCE",
    "NOT_APPLICABLE",
    "UNRESOLVED_SYSTEM_ERROR",
]
EngineerDecision = Literal["CONFIRMED", "OVERRIDDEN_PASS", "OVERRIDDEN_FAIL", "NEEDS_REVISION"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BoundingBox(BaseModel):
    """Normalized [0..1] bounding box on a document page."""

    x0: float = Field(ge=0.0, le=1.0)
    y0: float = Field(ge=0.0, le=1.0)
    x1: float = Field(ge=0.0, le=1.0)
    y1: float = Field(ge=0.0, le=1.0)


class CompiledRequirement(BaseModel):
    """Atomic, testable requirement compiled from a governing specification."""

    requirement_id: str
    jurisdiction_id: str
    jurisdiction: str
    source_document_id: str
    source_document: str
    source_version: str
    is_current_version: bool = True
    section: str
    source_page: int
    sheet_or_plate: str | None = None
    title: str
    requirement_text: str
    rule_type: RuleType
    discipline: str
    subject: str
    predicate: str
    operator: str | None = None
    value: float | str | bool | None = None
    unit: str | None = None
    conditions: list[str] = Field(default_factory=list)
    exceptions: list[str] = Field(default_factory=list)
    required_evidence: list[str] = Field(default_factory=list)
    synonyms: list[str] = Field(default_factory=list)
    drawing_conventions: list[str] = Field(default_factory=list)
    sheet_hints: list[str] = Field(default_factory=list)
    referenced_standards: list[str] = Field(default_factory=list)
    applicability_tags: list[str] = Field(default_factory=list)
    review_stages: list[str] = Field(default_factory=lambda: ["30-percent", "60-percent", "90-percent", "final"])
    compiler_confidence: float = Field(ge=0.0, le=1.0)
    source_bbox: BoundingBox | None = None


class CitationRecord(BaseModel):
    citation_id: str
    source_kind: Literal["jurisdiction", "project"]
    document_id: str
    document_title: str
    sheet_code: str | None = None
    section: str | None = None
    page_number: int
    modality: Literal["text", "table", "visual"]
    excerpt: str
    extracted_value: float | str | None = None
    extracted_unit: str | None = None
    bbox: BoundingBox | None = None
    relevance_score: float = 0.0
    entailment_verified: bool = True


class EvidenceSufficiencyResult(BaseModel):
    sufficient: bool
    missing: list[str] = Field(default_factory=list)
    reason: str
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class CitationVerificationResult(BaseModel):
    verified: bool
    entailment_score: float = Field(ge=0.0, le=1.0)
    rationale: str
    unsupported_claim_flagged: bool = False


class RetrievalCandidateTrace(BaseModel):
    block_id: str
    document_id: str
    document_title: str
    sheet_code: str | None = None
    page_number: int
    modality: Literal["text", "table", "visual"]
    heading_path: str
    snippet: str
    bm25_score: float
    dense_score: float
    visual_score: float
    rerank_score: float
    selected: bool
    bbox: BoundingBox | None = None


class ScaleDownTelemetry(BaseModel):
    mode: Literal["scaledown_live", "scaledown_hybrid_fallback", "deterministic_local"]
    endpoint_calls: list[str] = Field(default_factory=list)
    original_tokens: int = 0
    compressed_tokens: int = 0
    compression_ratio: float = 1.0
    latency_ms: float = 0.0
    calibrated_scores: dict[str, float] = Field(default_factory=dict)


class RequirementTrace(BaseModel):
    requirement_id: str
    generated_queries: list[str]
    applicability_decision: Literal["APPLICABLE", "NOT_APPLICABLE"]
    applicability_rationale: str
    candidates: list[RetrievalCandidateTrace]
    compressed_context_preview: str | None = None
    sufficiency: EvidenceSufficiencyResult | None = None
    evaluation_method: Literal[
        "not_applicable_filter",
        "insufficient_evidence_gate",
        "deterministic_predicate",
        "cross_document_predicate",
        "scaledown_cdm_semantic",
        "fault_handler",
    ]
    citation_verification: CitationVerificationResult | None = None
    scaledown_telemetry: ScaleDownTelemetry
    stage_timings_ms: dict[str, float] = Field(default_factory=dict)
    prompt_injection_detected: bool = False
    error_detail: str | None = None


class ReviewFinding(BaseModel):
    finding_id: str
    review_id: str
    requirement_id: str
    title: str
    discipline: str
    rule_type: RuleType
    governing_source: str
    source_version: str
    section: str
    source_page: int
    requirement_text: str
    applicability_rationale: str
    verdict: VerdictState
    claim: str
    why: str
    observed_value: str | None = None
    required_value: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_status: Literal["Sufficient", "Insufficient", "Not Applicable", "System Unresolved"]
    missing_evidence: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    requirement_citations: list[CitationRecord] = Field(default_factory=list)
    project_citations: list[CitationRecord] = Field(default_factory=list)
    citation_verified: bool = True
    cross_document: bool = False
    visual_evidence_used: bool = False
    version_conflict: bool = False
    prompt_injection_blocked: bool = False
    engineer_decision: EngineerDecision | None = None
    engineer_note: str | None = None
    latency_ms: float = 0.0


class ReviewManifest(BaseModel):
    """Coverage manifest built BEFORE inspecting project evidence and audited at completion."""

    review_id: str
    project_id: str
    project_name: str
    jurisdiction_id: str
    jurisdiction_version: str
    review_stage: str
    discipline: str
    total_registry_requirements: int
    requirements_expected: int
    requirements_evaluated: int
    supported_pass: int
    supported_fail: int
    insufficient_evidence: int
    not_applicable: int
    unresolved_system_error: int
    silent_skips: int
    coverage_rate: float
    total_original_tokens: int = 0
    total_compressed_tokens: int = 0
    token_savings_pct: float = 0.0
    total_latency_ms: float = 0.0
    created_at: datetime


# ── API Request / Response Payloads ──────────────────────────────────────────


class CreateProjectRequest(StrictModel):
    name: str
    description: str = ""
    jurisdiction_id: str = "omaha-ne"
    target_spec_version: str = "2024"
    review_stage: str = "60-percent"
    discipline: str = "roadway"
    road_class: str = "arterial"
    design_speed_mph: int = 40
    has_ada_ramps: bool = True
    has_storm_drainage: bool = True


class RunReviewRequest(StrictModel):
    jurisdiction_version: str = "2024"
    review_stage: str = "60-percent"
    discipline: str = "roadway"
    pipeline_mode: Literal[
        "evidence_complete",
        "hybrid_rag_rerank",
        "vector_rag_topk",
        "naive_full_text",
    ] = "evidence_complete"
    simulate_fault_on_requirement_id: str | None = None
    use_scaledown_live: bool = True


class EngineerFeedbackRequest(StrictModel):
    decision: EngineerDecision
    reason: str
    failure_category: Literal[
        "none",
        "retrieval_miss",
        "applicability_error",
        "interpretation_error",
        "standard_version_mismatch",
    ] = "none"


class RunEvalRequest(StrictModel):
    suite: str = "omaha_demo_v1"
    baselines: list[
        Literal[
            "naive_full_text",
            "vector_rag_topk",
            "hybrid_rag_rerank",
            "evidence_complete",
        ]
    ] = Field(
        default_factory=lambda: [
            "naive_full_text",
            "vector_rag_topk",
            "hybrid_rag_rerank",
            "evidence_complete",
        ]
    )


class ScaleDownConfigUpdate(StrictModel):
    api_key: str
    api_url: str = "https://api.scaledown.xyz"


class BaselineMetrics(BaseModel):
    system_id: str
    system_label: str
    purpose: str
    cases_total: int
    applicable_requirement_recall: float
    evidence_retrieval_recall_at_10: float
    review_coverage: float
    silent_skipped_checks: int
    citation_support_precision: float
    verdict_precision: float
    verdict_recall: float
    verdict_f1: float
    violation_false_negative_rate: float
    unsupported_confident_verdict_rate: float
    abstention_precision: float
    calibration_ece: float
    median_check_latency_ms: float
    total_suite_latency_ms: float
    estimated_tokens: int
    compressed_tokens: int


class EvalCaseResult(BaseModel):
    case_id: str
    mutation_family: str
    description: str
    requirement_id: str
    expected_verdict: VerdictState
    actual_verdict: VerdictState
    passed: bool
    confidence: float
    retrieval_hit_at_10: bool
    citation_supported: bool
    unsupported_confident: bool
    silent_skip: bool
    latency_ms: float
    failure_note: str | None = None


class EvalRunResponse(BaseModel):
    eval_id: str
    suite: str
    created_at: datetime
    target_checks: dict[str, dict[str, Any]]
    baselines: list[BaselineMetrics]
    per_case_results: list[EvalCaseResult]
    failure_analysis: list[EvalCaseResult]
    artifacts_dir: str
