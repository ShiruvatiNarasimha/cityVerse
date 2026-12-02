export type RuleType = "deterministic" | "semantic" | "judgment_required"

export type VerdictState =
  | "SUPPORTED_PASS"
  | "SUPPORTED_FAIL"
  | "INSUFFICIENT_EVIDENCE"
  | "NOT_APPLICABLE"
  | "UNRESOLVED_SYSTEM_ERROR"

export type EngineerDecision =
  | "CONFIRMED"
  | "OVERRIDDEN_PASS"
  | "OVERRIDDEN_FAIL"
  | "NEEDS_REVISION"

export type PipelineMode =
  | "evidence_complete"
  | "hybrid_rag_rerank"
  | "vector_rag_topk"
  | "naive_full_text"

export interface BoundingBox {
  x0: number
  y0: number
  x1: number
  y1: number
}

export interface CompiledRequirement {
  requirement_id: string
  jurisdiction_id: string
  jurisdiction: string
  source_document_id: string
  source_document: string
  source_version: string
  is_current_version: boolean
  section: string
  source_page: number
  sheet_or_plate: string | null
  title: string
  requirement_text: string
  rule_type: RuleType
  discipline: string
  subject: string
  predicate: string
  operator: string | null
  value: number | string | boolean | null
  unit: string | null
  conditions: string[]
  exceptions: string[]
  required_evidence: string[]
  synonyms: string[]
  drawing_conventions: string[]
  sheet_hints: string[]
  referenced_standards: string[]
  applicability_tags: string[]
  review_stages: string[]
  compiler_confidence: number
  source_bbox: BoundingBox | null
}

export interface CitationRecord {
  citation_id: string
  source_kind: "jurisdiction" | "project"
  document_id: string
  document_title: string
  sheet_code: string | null
  section: string | null
  page_number: number
  modality: "text" | "table" | "visual"
  excerpt: string
  extracted_value: number | string | null
  extracted_unit: string | null
  bbox: BoundingBox | null
  relevance_score: number
  entailment_verified: boolean
}

export interface RetrievalCandidateTrace {
  block_id: string
  document_id: string
  document_title: string
  sheet_code: string | null
  page_number: number
  modality: "text" | "table" | "visual"
  heading_path: string
  snippet: string
  bm25_score: number
  dense_score: number
  visual_score: number
  rerank_score: number
  selected: boolean
  bbox: BoundingBox | null
}

export interface EvidenceSufficiencyResult {
  sufficient: boolean
  missing: string[]
  reason: string
  confidence: number
}

export interface CitationVerificationResult {
  verified: boolean
  entailment_score: number
  rationale: string
  unsupported_claim_flagged: boolean
}

export interface ScaleDownTelemetry {
  mode: "scaledown_live" | "scaledown_hybrid_fallback" | "deterministic_local"
  endpoint_calls: string[]
  original_tokens: number
  compressed_tokens: number
  compression_ratio: number
  latency_ms: number
  calibrated_scores: Record<string, number>
}

export interface RequirementTrace {
  requirement_id: string
  generated_queries: string[]
  applicability_decision: "APPLICABLE" | "NOT_APPLICABLE"
  applicability_rationale: string
  candidates: RetrievalCandidateTrace[]
  compressed_context_preview: string | null
  sufficiency: EvidenceSufficiencyResult | null
  evaluation_method:
    | "not_applicable_filter"
    | "insufficient_evidence_gate"
    | "deterministic_predicate"
    | "cross_document_predicate"
    | "scaledown_cdm_semantic"
    | "fault_handler"
  citation_verification: CitationVerificationResult | null
  scaledown_telemetry: ScaleDownTelemetry
  stage_timings_ms: Record<string, number>
  prompt_injection_detected: boolean
  error_detail: string | null
}

export interface ReviewFinding {
  finding_id: string
  review_id: string
  requirement_id: string
  title: string
  discipline: string
  rule_type: RuleType
  governing_source: string
  source_version: string
  section: string
  source_page: number
  requirement_text: string
  applicability_rationale: string
  verdict: VerdictState
  claim: string
  why: string
  observed_value: string | null
  required_value: string | null
  confidence: number
  evidence_status: "Sufficient" | "Insufficient" | "Not Applicable" | "System Unresolved"
  missing_evidence: string[]
  uncertainties: string[]
  requirement_citations: CitationRecord[]
  project_citations: CitationRecord[]
  citation_verified: boolean
  cross_document: boolean
  visual_evidence_used: boolean
  version_conflict: boolean
  prompt_injection_blocked: boolean
  engineer_decision: EngineerDecision | null
  engineer_note: string | null
  latency_ms: number
}

export interface ReviewManifest {
  review_id: string
  project_id: string
  project_name: string
  jurisdiction_id: string
  jurisdiction_version: string
  review_stage: string
  discipline: string
  total_registry_requirements: number
  requirements_expected: number
  requirements_evaluated: number
  supported_pass: number
  supported_fail: number
  insufficient_evidence: number
  not_applicable: number
  unresolved_system_error: number
  silent_skips: number
  coverage_rate: number
  total_original_tokens: number
  total_compressed_tokens: number
  token_savings_pct: number
  total_latency_ms: number
  created_at: string
}

export interface ProjectDocumentSummary {
  id: string
  project_id: string
  title: string
  doc_category: string
  sheet_code: string | null
  revision: string
  page_count: number
  created_at: string
}

export interface ProjectRecord {
  id: string
  name: string
  description: string
  jurisdiction_id: string
  target_spec_version: string
  review_stage: string
  discipline: string
  road_class: string
  design_speed_mph: number
  has_ada_ramps: boolean
  has_storm_drainage: boolean
  variant_label: string
  injected_mutations: string[]
  created_at: string
  documents: ProjectDocumentSummary[]
  latest_review: ReviewManifest | null
}

export interface BaselineMetrics {
  system_id: string
  system_label: string
  purpose: string
  cases_total: number
  applicable_requirement_recall: number
  evidence_retrieval_recall_at_10: number
  review_coverage: number
  silent_skipped_checks: number
  citation_support_precision: number
  verdict_precision: number
  verdict_recall: number
  verdict_f1: number
  violation_false_negative_rate: number
  unsupported_confident_verdict_rate: number
  abstention_precision: number
  calibration_ece: number
  median_check_latency_ms: number
  total_suite_latency_ms: number
  estimated_tokens: number
  compressed_tokens: number
}

export interface EvalCaseResult {
  case_id: string
  mutation_family: string
  description: string
  requirement_id: string
  expected_verdict: VerdictState
  actual_verdict: VerdictState
  passed: boolean
  confidence: number
  retrieval_hit_at_10: boolean
  citation_supported: boolean
  unsupported_confident: boolean
  silent_skip: boolean
  latency_ms: number
  failure_note: string | null
}

export interface EvalRunPayload {
  eval_id: string
  suite: string
  created_at: string
  target_checks: Record<string, { target: string; actual: number; met: boolean }>
  baselines: BaselineMetrics[]
  per_case_results: EvalCaseResult[]
  failure_analysis: EvalCaseResult[]
  artifacts_dir: string
}

export interface ScaleDownStatus {
  configured: boolean
  masked_key: string | null
  api_url: string
  supported_endpoints: string[]
  regression_cases_captured: number
  engineer_feedback_count: number
}
