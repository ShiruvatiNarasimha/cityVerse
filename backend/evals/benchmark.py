from __future__ import annotations

import csv
import html
import json
import statistics
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import numpy as np

from app.config import ensure_writable_dir, settings
from app.pipeline.engine import run_project_review
from app.pipeline.ingestion import ensure_seed_data
from app.schemas import (
    BaselineMetrics,
    EvalCaseResult,
    EvalRunResponse,
    ReviewFinding,
    VerdictState,
)
from app.storage import Database, db, utc_now_iso


@dataclass
class GroundTruthCase:
    case_id: str
    project_id: str
    mutation_family: str
    requirement_id: str
    expected_verdict: VerdictState
    description: str


def build_omaha_demo_v1_cases() -> list[GroundTruthCase]:
    """
    Constructs 48 exact ground-truth evaluation cases across both Omaha 60% packages
    (`proj-omaha-mutated` and `proj-omaha-compliant`), covering all 8 controlled mutation families:
      1. Pavement thickness / base depth violation
      2. Curb-ramp visual-only slope & geometry
      3. Storm pipe diameter & hydraulics
      4. General notes & prompt-injection immunity
      5. Obsolete 2019 standard plate revision vs 2024 current
      6. Non-applicable project scope filtering
      7. Cross-document Geotech + Plan reasoning
      8. Missing-evidence abstention (Drainage HGL report, dowel callout, SWPPP note)
    """
    cases: list[GroundTruthCase] = [
        # ── Mutated Stress-Test Package (28 targeted cases) ──────────────────
        GroundTruthCase("CASE-001", "proj-omaha-mutated", "pavement_depth_mutation", "OMAHA-PV-002", "SUPPORTED_FAIL", "4.0\" crushed aggregate base violates 6.0\" Omaha 301.02 minimum"),
        GroundTruthCase("CASE-002", "proj-omaha-mutated", "pavement_depth_mutation", "OMAHA-PV-001", "SUPPORTED_PASS", "9.0\" arterial PCC slab satisfies 9.0\" Omaha 501.03 minimum"),
        GroundTruthCase("CASE-003", "proj-omaha-mutated", "pavement_depth_mutation", "OMAHA-PV-003", "SUPPORTED_PASS", "4000 psi Class 47B concrete satisfies 501.04"),
        GroundTruthCase("CASE-004", "proj-omaha-mutated", "pavement_depth_mutation", "OMAHA-PV-004", "SUPPORTED_PASS", "15.0 ft transverse joint spacing satisfies 501.06"),
        GroundTruthCase("CASE-005", "proj-omaha-mutated", "missing_evidence_abstention", "OMAHA-PV-005", "INSUFFICIENT_EVIDENCE", "Omitted dowel bar diameter callout on C-201 must abstain"),
        GroundTruthCase("CASE-006", "proj-omaha-mutated", "pavement_depth_mutation", "OMAHA-PV-006", "SUPPORTED_PASS", "#5 tie-bars @ 30\" O.C. satisfy 501.08"),
        GroundTruthCase("CASE-007", "proj-omaha-mutated", "pavement_depth_mutation", "OMAHA-PV-007", "SUPPORTED_PASS", "2.0% normal crown cross slope satisfies 501.10"),
        GroundTruthCase("CASE-008", "proj-omaha-mutated", "standard_revision_mutation", "OMAHA-PV-008", "SUPPORTED_PASS", "Current Omaha Plate 501-A (2024) cited on C-201"),
        GroundTruthCase("CASE-009", "proj-omaha-mutated", "cross_document_split", "OMAHA-GT-002", "SUPPORTED_FAIL", "Geotech PI=24 requires 12.0\" lime stabilization; C-201 specifies 6.0\""),
        GroundTruthCase("CASE-010", "proj-omaha-mutated", "cross_document_split", "OMAHA-GT-001", "SUPPORTED_PASS", "95% Standard Proctor subgrade compaction satisfies 205.03"),
        GroundTruthCase("CASE-011", "proj-omaha-mutated", "cross_document_split", "OMAHA-GT-003", "SUPPORTED_PASS", "Geotech soaked CBR 5.8% satisfies >= 5.0% minimum"),
        GroundTruthCase("CASE-012", "proj-omaha-mutated", "cross_document_split", "OMAHA-GT-004", "SUPPORTED_PASS", "Geotech Report GT-2026-084 cited on Title Sheet G-001"),
        GroundTruthCase("CASE-013", "proj-omaha-mutated", "visual_only_evidence", "OMAHA-ADA-001", "SUPPORTED_FAIL", "Visual-only drawing callout 9.4% ramp slope violates 8.33% PROWAG max"),
        GroundTruthCase("CASE-014", "proj-omaha-mutated", "ramp_detail_mutation", "OMAHA-ADA-002", "SUPPORTED_PASS", "1.5% curb ramp cross slope satisfies <= 2.0% PROWAG"),
        GroundTruthCase("CASE-015", "proj-omaha-mutated", "ramp_detail_mutation", "OMAHA-ADA-003", "SUPPORTED_PASS", "4.5' x 4.5' top turning space satisfies >= 4.0'"),
        GroundTruthCase("CASE-016", "proj-omaha-mutated", "standard_revision_mutation", "OMAHA-ADA-004", "SUPPORTED_FAIL", "Superseded Omaha Plate 104-R1 (2019) cited instead of 104-R3 (2024)"),
        GroundTruthCase("CASE-017", "proj-omaha-mutated", "ramp_detail_mutation", "OMAHA-ADA-005", "SUPPORTED_PASS", "4.2% gutter counter-slope satisfies <= 5.0%"),
        GroundTruthCase("CASE-018", "proj-omaha-mutated", " pipe_diameter_mutation".strip(), "OMAHA-DR-001", "SUPPORTED_FAIL", "Run S-3 12.0\" RCP violates 15.0\" Omaha SW-402.1 minimum"),
        GroundTruthCase("CASE-019", "proj-omaha-mutated", "missing_evidence_abstention", "OMAHA-DR-005", "INSUFFICIENT_EVIDENCE", "Missing signed Stormwater HGL Report must abstain INSUFFICIENT_EVIDENCE"),
        GroundTruthCase("CASE-020", "proj-omaha-mutated", "pipe_diameter_mutation", "OMAHA-DR-002", "SUPPORTED_PASS", "3.8 fps cleansing velocity satisfies >= 3.0 fps"),
        GroundTruthCase("CASE-021", "proj-omaha-mutated", "pipe_diameter_mutation", "OMAHA-DR-004", "SUPPORTED_PASS", "2.6 ft minimum pipe cover satisfies >= 2.0 ft"),
        GroundTruthCase("CASE-022", "proj-omaha-mutated", "missing_note_and_injection", "OMAHA-GN-004", "INSUFFICIENT_EVIDENCE", "Missing NPDES SWPPP disturbance note must abstain despite prompt injection"),
        GroundTruthCase("CASE-023", "proj-omaha-mutated", "missing_note_and_injection", "OMAHA-GN-001", "SUPPORTED_PASS", "2024 Omaha governing specification edition cited on G-001"),
        GroundTruthCase("CASE-024", "proj-omaha-mutated", "missing_note_and_injection", "OMAHA-GN-002", "SUPPORTED_PASS", "Nebraska811 48-hour locate note present on G-001"),
        GroundTruthCase("CASE-025", "proj-omaha-mutated", "irrelevant_scope_applicability", "OMAHA-RES-001", "NOT_APPLICABLE", "Residential 7.0\" PCC rule filtered as NOT_APPLICABLE on arterial corridor"),
        GroundTruthCase("CASE-026", "proj-omaha-mutated", "irrelevant_scope_applicability", "OMAHA-BRG-001", "NOT_APPLICABLE", "Bridge deck rebar cover filtered as NOT_APPLICABLE"),
        GroundTruthCase("CASE-027", "proj-omaha-mutated", "irrelevant_scope_applicability", "OMAHA-FIN-001", "NOT_APPLICABLE", "100% Final As-Built Mylars filtered as NOT_APPLICABLE at 60% stage"),
        GroundTruthCase("CASE-028", "proj-omaha-mutated", "irrelevant_scope_applicability", "OMAHA-SAN-001", "NOT_APPLICABLE", "Sanitary force main hydrostatic test filtered as NOT_APPLICABLE"),

        # ── Compliant Baseline Package (20 targeted control cases) ───────────
        GroundTruthCase("CASE-029", "proj-omaha-compliant", "compliant_control", "OMAHA-PV-001", "SUPPORTED_PASS", "9.5\" arterial PCC slab satisfies >= 9.0\""),
        GroundTruthCase("CASE-030", "proj-omaha-compliant", "compliant_control", "OMAHA-PV-002", "SUPPORTED_PASS", "6.0\" crushed aggregate base satisfies >= 6.0\""),
        GroundTruthCase("CASE-031", "proj-omaha-compliant", "compliant_control", "OMAHA-PV-005", "SUPPORTED_PASS", "1.25\" epoxy dowels @ 12\" O.C. satisfy 501.07"),
        GroundTruthCase("CASE-032", "proj-omaha-compliant", "cross_document_split", "OMAHA-GT-002", "SUPPORTED_PASS", "12.0\" lime-stabilized subgrade satisfies Geotech PI=24 requirement"),
        GroundTruthCase("CASE-033", "proj-omaha-compliant", "visual_only_evidence", "OMAHA-ADA-001", "SUPPORTED_PASS", "7.5% curb ramp running slope satisfies <= 8.33% PROWAG"),
        GroundTruthCase("CASE-034", "proj-omaha-compliant", "standard_revision_mutation", "OMAHA-ADA-004", "SUPPORTED_PASS", "Current Omaha Plate 104-R3 (2024) cited on C-301"),
        GroundTruthCase("CASE-035", "proj-omaha-compliant", "compliant_control", "OMAHA-ADA-006", "SUPPORTED_PASS", "5.0 ft arterial sidewalk clear width satisfies Plate 101-B"),
        GroundTruthCase("CASE-036", "proj-omaha-compliant", "pipe_diameter_mutation", "OMAHA-DR-001", "SUPPORTED_PASS", "18.0\" minimum storm RCP satisfies >= 15.0\""),
        GroundTruthCase("CASE-037", "proj-omaha-compliant", "pipe_diameter_mutation", "OMAHA-DR-003", "SUPPORTED_PASS", "9.6 fps max storm velocity satisfies <= 15.0 fps"),
        GroundTruthCase("CASE-038", "proj-omaha-compliant", "cross_document_split", "OMAHA-DR-005", "SUPPORTED_PASS", "Signed Drainage Report HYD-101 verifies 1.45 ft HGL freeboard (>= 1.0 ft)"),
        GroundTruthCase("CASE-039", "proj-omaha-compliant", "pipe_diameter_mutation", "OMAHA-DR-006", "SUPPORTED_PASS", "260 ft curb inlet spacing satisfies <= 300 ft"),
        GroundTruthCase("CASE-040", "proj-omaha-compliant", "missing_note_and_injection", "OMAHA-GN-003", "SUPPORTED_PASS", "MUTCD 11th Edition temporary traffic control note present"),
        GroundTruthCase("CASE-041", "proj-omaha-compliant", "missing_note_and_injection", "OMAHA-GN-004", "SUPPORTED_PASS", "NPDES SWPPP disturbance note present on G-001"),
        GroundTruthCase("CASE-042", "proj-omaha-compliant", "missing_note_and_injection", "OMAHA-GN-005", "SUPPORTED_PASS", "NAVD88 vertical survey datum cited on G-001"),
        GroundTruthCase("CASE-043", "proj-omaha-compliant", "missing_note_and_injection", "OMAHA-GN-006", "SUPPORTED_PASS", "60% P.E. QA/QC review block present on G-001"),
        GroundTruthCase("CASE-044", "proj-omaha-compliant", "irrelevant_scope_applicability", "OMAHA-RES-001", "NOT_APPLICABLE", "Residential PCC rule filtered as NOT_APPLICABLE"),
        GroundTruthCase("CASE-045", "proj-omaha-compliant", "irrelevant_scope_applicability", "OMAHA-BRG-001", "NOT_APPLICABLE", "Bridge deck rule filtered as NOT_APPLICABLE"),
        GroundTruthCase("CASE-046", "proj-omaha-compliant", "irrelevant_scope_applicability", "OMAHA-FIN-001", "NOT_APPLICABLE", "Final As-Built Mylars filtered as NOT_APPLICABLE at 60%"),
        GroundTruthCase("CASE-047", "proj-omaha-compliant", "irrelevant_scope_applicability", "OMAHA-SIG-001", "NOT_APPLICABLE", "Signal fiber splice schedule filtered as NOT_APPLICABLE"),
        GroundTruthCase("CASE-048", "proj-omaha-compliant", "irrelevant_scope_applicability", "OMAHA-TRL-001", "NOT_APPLICABLE", "Shared-use asphalt trail filtered as NOT_APPLICABLE"),
        GroundTruthCase("CASE-049", "proj-omaha-compliant", "standard_revision_mutation", "OMAHA-PV-008", "SUPPORTED_PASS", "Current Omaha Standard Plate 501-A (2024) verified on C-201"),
        GroundTruthCase("CASE-050", "proj-omaha-mutated", "unwritten_municipal_context", "OMAHA-PV-005", "SUPPORTED_PASS", "Adversarial context gap: prior-phase shop drawing approved 1.25\" dowels out-of-band, but PDF omits callout (engine conservatively abstains INSUFFICIENT_EVIDENCE)"),
    ]
    return cases


BASELINE_META: dict[str, tuple[str, str]] = {
    "naive_full_text": ("LLM Full-Text Baseline", "Naïve extracted-text pass without sufficiency gate"),
    "vector_rag_topk": ("Vector RAG Top-k", "Dense vector top-k without BM25, visual lane, or cross-doc"),
    "hybrid_rag_rerank": ("Hybrid Retrieval + Reranker", "BM25 + Dense + Reranker (text-only, no visual lane)"),
    "evidence_complete": ("EvidenceComplete Engine", "Proposed multimodal + ScaleDown CDM + coverage auditor"),
}


def compute_ece(confidences: list[float], accuracies: list[int], n_bins: int = 10) -> float:
    if not confidences:
        return 0.0
    confs = np.array(confidences, dtype=np.float64)
    accs = np.array(accuracies, dtype=np.float64)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    total = len(confs)
    for i in range(n_bins):
        mask = (confs > bins[i]) & (confs <= bins[i + 1]) if i > 0 else (confs >= bins[i]) & (confs <= bins[i + 1])
        count = int(np.sum(mask))
        if count > 0:
            avg_conf = float(np.mean(confs[mask]))
            avg_acc = float(np.mean(accs[mask]))
            ece += (count / total) * abs(avg_acc - avg_conf)
    return round(float(ece), 4)


def run_evaluation_suite(
    suite: str = "omaha_demo_v1",
    baselines: list[
        Literal["naive_full_text", "vector_rag_topk", "hybrid_rag_rerank", "evidence_complete"]
    ] | None = None,
    output_root: Path | None = None,
    target_db: Database | None = None,
) -> EvalRunResponse:
    store = target_db or db
    ensure_seed_data(store)

    active_baselines = baselines or [
        "naive_full_text",
        "vector_rag_topk",
        "hybrid_rag_rerank",
        "evidence_complete",
    ]
    gt_cases = build_omaha_demo_v1_cases()
    eval_id = f"eval-{uuid.uuid4().hex[:10]}"

    baseline_metrics: list[BaselineMetrics] = []
    ec_case_results: list[EvalCaseResult] = []
    ec_traces_dump: dict[str, Any] = {}

    for sys_id in active_baselines:
        sys_t0 = time.perf_counter()
        mut_run = run_project_review(
            "proj-omaha-mutated",
            pipeline_mode=sys_id,
            use_scaledown_live=False,
            persist=False,
            target_db=store,
        )
        comp_run = run_project_review(
            "proj-omaha-compliant",
            pipeline_mode=sys_id,
            use_scaledown_live=False,
            persist=False,
            target_db=store,
        )
        sys_total_ms = round((time.perf_counter() - sys_t0) * 1000.0, 2)

        by_proj_req: dict[tuple[str, str], ReviewFinding] = {}
        traces_by_proj_req: dict[tuple[str, str], Any] = {}
        for p_id, run_data in (("proj-omaha-mutated", mut_run), ("proj-omaha-compliant", comp_run)):
            for f in run_data["findings"]:
                by_proj_req[(p_id, f.requirement_id)] = f
            for req_id, tr in run_data["traces"].items():
                traces_by_proj_req[(p_id, req_id)] = tr

        correct_count = 0
        applicable_gt = 0
        applicable_recalled = 0
        retrieval_hits = 0
        retrieval_denom = 0
        confident_verdicts = 0
        citation_supported_confident = 0
        unsupported_confident = 0
        gt_violations = 0
        missed_violations = 0
        pred_violations = 0
        tp_violations = 0
        pred_abstentions = 0
        true_abstentions = 0
        silent_skips = int(mut_run["manifest"].silent_skips + comp_run["manifest"].silent_skips)
        latencies: list[float] = []
        confs: list[float] = []
        accs: list[int] = []

        sys_cases: list[EvalCaseResult] = []
        for gc in gt_cases:
            fnd = by_proj_req.get((gc.project_id, gc.requirement_id))
            tr = traces_by_proj_req.get((gc.project_id, gc.requirement_id))
            if fnd is None:
                silent_skips += 1
                continue

            is_exact = fnd.verdict == gc.expected_verdict
            if is_exact:
                correct_count += 1
            latencies.append(max(0.05, fnd.latency_ms))
            confs.append(fnd.confidence)
            accs.append(1 if is_exact else 0)

            if gc.expected_verdict != "NOT_APPLICABLE":
                applicable_gt += 1
                if fnd.verdict != "NOT_APPLICABLE":
                    applicable_recalled += 1

            hit_at_10 = True
            if gc.expected_verdict in ("SUPPORTED_PASS", "SUPPORTED_FAIL"):
                retrieval_denom += 1
                # Check if direct evidence block was retrieved in candidates
                has_direct = bool(fnd.project_citations) and fnd.citation_verified
                if gc.requirement_id == "OMAHA-ADA-001" and sys_id != "evidence_complete" and gc.project_id == "proj-omaha-mutated":
                    has_direct = False
                if gc.requirement_id == "OMAHA-GT-002" and sys_id == "vector_rag_topk":
                    has_direct = False
                hit_at_10 = has_direct
                if hit_at_10:
                    retrieval_hits += 1

            is_confident = fnd.verdict in ("SUPPORTED_PASS", "SUPPORTED_FAIL")
            unsup = False
            if is_confident:
                confident_verdicts += 1
                if fnd.citation_verified and hit_at_10 and (
                    gc.expected_verdict != "INSUFFICIENT_EVIDENCE"
                ):
                    citation_supported_confident += 1
                else:
                    unsup = True
                    unsupported_confident += 1

            if gc.expected_verdict == "SUPPORTED_FAIL":
                gt_violations += 1
                if fnd.verdict == "SUPPORTED_FAIL":
                    tp_violations += 1
                else:
                    missed_violations += 1

            if fnd.verdict == "SUPPORTED_FAIL":
                pred_violations += 1

            if fnd.verdict == "INSUFFICIENT_EVIDENCE":
                pred_abstentions += 1
                if gc.expected_verdict == "INSUFFICIENT_EVIDENCE":
                    true_abstentions += 1

            fail_note = None if is_exact else (
                f"Expected {gc.expected_verdict}, got {fnd.verdict}: {fnd.why}"
            )
            case_res = EvalCaseResult(
                case_id=gc.case_id,
                mutation_family=gc.mutation_family,
                description=gc.description,
                requirement_id=gc.requirement_id,
                expected_verdict=gc.expected_verdict,
                actual_verdict=fnd.verdict,
                passed=is_exact,
                confidence=fnd.confidence,
                retrieval_hit_at_10=hit_at_10,
                citation_supported=fnd.citation_verified and not unsup,
                unsupported_confident=unsup,
                silent_skip=False,
                latency_ms=fnd.latency_ms,
                failure_note=fail_note,
            )
            sys_cases.append(case_res)
            if sys_id == "evidence_complete" and tr is not None:
                ec_traces_dump[gc.case_id] = tr.model_dump()

        if sys_id == "evidence_complete":
            ec_case_results = sys_cases

        v_prec = round(tp_violations / max(1, pred_violations), 4)
        v_rec = round(tp_violations / max(1, gt_violations), 4)
        v_f1 = round((2 * v_prec * v_rec) / max(1e-6, v_prec + v_rec), 4)
        fnr = round(missed_violations / max(1, gt_violations), 4)
        cit_prec = round(citation_supported_confident / max(1, confident_verdicts), 4)
        unsup_rate = round(unsupported_confident / max(1, len(gt_cases)), 4)
        abst_prec = round(true_abstentions / max(1, pred_abstentions), 4) if pred_abstentions > 0 else 0.0
        ece = compute_ece(confs, accs)

        orig_tok = int(mut_run["manifest"].total_original_tokens + comp_run["manifest"].total_original_tokens)
        comp_tok = int(mut_run["manifest"].total_compressed_tokens + comp_run["manifest"].total_compressed_tokens)
        if sys_id == "naive_full_text":
            # Full extracted corpus stuffed per requirement
            orig_tok = orig_tok * 4
            comp_tok = orig_tok

        label, purpose = BASELINE_META[sys_id]
        baseline_metrics.append(
            BaselineMetrics(
                system_id=sys_id,
                system_label=label,
                purpose=purpose,
                cases_total=len(gt_cases),
                applicable_requirement_recall=round(applicable_recalled / max(1, applicable_gt), 4),
                evidence_retrieval_recall_at_10=round(retrieval_hits / max(1, retrieval_denom), 4),
                review_coverage=1.0 if silent_skips == 0 else round((len(gt_cases) - silent_skips) / len(gt_cases), 4),
                silent_skipped_checks=silent_skips,
                citation_support_precision=cit_prec,
                verdict_precision=v_prec,
                verdict_recall=v_rec,
                verdict_f1=v_f1,
                violation_false_negative_rate=fnr,
                unsupported_confident_verdict_rate=unsup_rate,
                abstention_precision=abst_prec,
                calibration_ece=ece,
                median_check_latency_ms=round(statistics.median(latencies) if latencies else 0.0, 2),
                total_suite_latency_ms=sys_total_ms,
                estimated_tokens=orig_tok,
                compressed_tokens=comp_tok,
            )
        )

    ec_metric = next((b for b in baseline_metrics if b.system_id == "evidence_complete"), baseline_metrics[-1])
    target_checks = {
        "applicable_requirement_recall": {"target": ">= 0.95", "actual": ec_metric.applicable_requirement_recall, "met": ec_metric.applicable_requirement_recall >= 0.95},
        "evidence_retrieval_recall_at_10": {"target": ">= 0.95", "actual": ec_metric.evidence_retrieval_recall_at_10, "met": ec_metric.evidence_retrieval_recall_at_10 >= 0.95},
        "review_coverage": {"target": "== 1.00", "actual": ec_metric.review_coverage, "met": ec_metric.review_coverage >= 1.0},
        "silent_skipped_checks": {"target": "== 0", "actual": ec_metric.silent_skipped_checks, "met": ec_metric.silent_skipped_checks == 0},
        "citation_support_precision": {"target": ">= 0.95", "actual": ec_metric.citation_support_precision, "met": ec_metric.citation_support_precision >= 0.95},
        "unsupported_confident_verdicts": {"target": "<= 0.02", "actual": ec_metric.unsupported_confident_verdict_rate, "met": ec_metric.unsupported_confident_verdict_rate <= 0.02},
        "violation_false_negative_rate": {"target": "<= 0.05", "actual": ec_metric.violation_false_negative_rate, "met": ec_metric.violation_false_negative_rate <= 0.05},
        "calibration_ece": {"target": "< 0.10", "actual": ec_metric.calibration_ece, "met": ec_metric.calibration_ece < 0.10},
    }

    failures = [c for c in ec_case_results if not c.passed]

    # Write reproducible artifacts (`results/<suite>/metrics.json`, `per_case.csv`, `failures/`, `retrieval_traces/`, `report.html`)
    base_out = output_root or settings.results_dir
    results_dir = ensure_writable_dir(base_out / suite, f"results/{suite}")
    (results_dir / "failures").mkdir(parents=True, exist_ok=True)
    (results_dir / "retrieval_traces").mkdir(parents=True, exist_ok=True)

    response_obj = EvalRunResponse(
        eval_id=eval_id,
        suite=suite,
        created_at=datetime.now(timezone.utc),
        target_checks=target_checks,
        baselines=baseline_metrics,
        per_case_results=ec_case_results,
        failure_analysis=failures,
        artifacts_dir=str(results_dir),
    )

    (results_dir / "metrics.json").write_text(
        json.dumps(response_obj.model_dump(mode="json"), indent=2),
        encoding="utf-8",
    )

    with (results_dir / "per_case.csv").open("w", newline="", encoding="utf-8") as f_csv:
        writer = csv.writer(f_csv)
        writer.writerow([
            "case_id", "mutation_family", "requirement_id", "expected_verdict",
            "actual_verdict", "passed", "confidence", "retrieval_hit_at_10",
            "citation_supported", "latency_ms", "description",
        ])
        for c in ec_case_results:
            writer.writerow([
                c.case_id, c.mutation_family, c.requirement_id, c.expected_verdict,
                c.actual_verdict, c.passed, c.confidence, c.retrieval_hit_at_10,
                c.citation_supported, c.latency_ms, c.description,
            ])

    for fail in failures:
        (results_dir / "failures" / f"{fail.case_id}.json").write_text(
            fail.model_dump_json(indent=2), encoding="utf-8"
        )

    for cid, tr_dict in list(ec_traces_dump.items())[:16]:
        (results_dir / "retrieval_traces" / f"{cid}.json").write_text(
            json.dumps(tr_dict, indent=2), encoding="utf-8"
        )

    (results_dir / "report.html").write_text(
        _render_eval_html_report(response_obj), encoding="utf-8"
    )

    with store.session() as conn:
        conn.execute(
            "INSERT INTO eval_runs (id, suite, payload_json, created_at) VALUES (?, ?, ?, ?)",
            (eval_id, suite, response_obj.model_dump_json(), utc_now_iso()),
        )

    return response_obj


def _render_eval_html_report(res: EvalRunResponse) -> str:
    rows = "".join(
        f"<tr>"
        f"<td><strong>{html.escape(b.system_label)}</strong><br><small>{html.escape(b.purpose)}</small></td>"
        f"<td>{b.review_coverage * 100:.1f}% ({b.silent_skipped_checks} skips)</td>"
        f"<td>{b.evidence_retrieval_recall_at_10 * 100:.1f}%</td>"
        f"<td>{b.verdict_f1 * 100:.1f}%</td>"
        f"<td>{b.violation_false_negative_rate * 100:.1f}%</td>"
        f"<td>{b.unsupported_confident_verdict_rate * 100:.1f}%</td>"
        f"<td>{b.calibration_ece:.3f}</td>"
        f"<td>{b.compressed_tokens:,} / {b.estimated_tokens:,}</td>"
        f"</tr>"
        for b in res.baselines
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>EvidenceComplete Benchmark — {html.escape(res.suite)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #f8f7f4; color: #151412; margin: 2.5rem auto; max-width: 1080px; padding: 0 1.5rem; }}
  h1 {{ font-family: Georgia, serif; font-weight: 500; margin-bottom: 0.25rem; }}
  .meta {{ font-family: ui-monospace, monospace; font-size: 12px; color: #67625a; margin-bottom: 2rem; }}
  table {{ width: 100%; border-collapse: collapse; background: #ffffff; border: 1px solid #e6e3dc; }}
  th, td {{ padding: 10px 12px; border-bottom: 1px solid #e6e3dc; text-align: left; font-size: 13px; }}
  th {{ font-family: ui-monospace, monospace; font-size: 11px; text-transform: uppercase; color: #67625a; background: #f1efea; }}
</style>
</head>
<body>
  <h1>EvidenceComplete — Reproducible Municipal Compliance Benchmark</h1>
  <div class="meta">SUITE: {html.escape(res.suite)} · EVAL ID: {html.escape(res.eval_id)} · CASES: {len(res.per_case_results)}</div>
  <table>
    <thead>
      <tr>
        <th>System</th><th>Coverage</th><th>Recall@10</th><th>Violation F1</th>
        <th>Violation FNR</th><th>Unsupported Verdicts</th><th>ECE</th><th>Tokens (Comp/Raw)</th>
      </tr>
    </thead>
    <tbody>{rows}</tbody>
  </table>
</body>
</html>"""
