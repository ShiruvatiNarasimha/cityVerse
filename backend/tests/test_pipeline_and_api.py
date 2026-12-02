from __future__ import annotations

from pathlib import Path

import pymupdf

from app.main import bootstrap_workspace_state
from app.pipeline.compiler import compile_jurisdiction_documents, compute_version_diff
from app.pipeline.engine import run_project_review
from app.pipeline.ingestion import ensure_seed_data, ingest_uploaded_pdf
from app.routers import jurisdictions, projects, reviews, settings as settings_router
from app.schemas import CreateProjectRequest, EngineerFeedbackRequest, RunReviewRequest
from app.storage import Database, db, utc_now_iso
from evals.benchmark import run_evaluation_suite


def test_end_to_end_compliant_and_mutated_reviews() -> None:
    bootstrap_workspace_state()

    # 1. Compliant baseline review: 30 SUPPORTED_PASS, 0 FAIL, 0 INSUFFICIENT, 6 N/A, 0 SILENT_SKIPS
    comp = run_project_review("proj-omaha-compliant", persist=True, use_scaledown_live=False)
    m_comp = comp["manifest"]
    assert m_comp.total_registry_requirements == 36
    assert m_comp.requirements_expected == 30
    assert m_comp.requirements_evaluated == 30
    assert m_comp.supported_pass == 30
    assert m_comp.supported_fail == 0
    assert m_comp.insufficient_evidence == 0
    assert m_comp.not_applicable == 6
    assert m_comp.silent_skips == 0

    # Every SUPPORTED_PASS must carry >=1 governing citation AND >=1 project citation
    for f in comp["findings"]:
        if f.verdict == "SUPPORTED_PASS":
            assert len(f.requirement_citations) >= 1
            assert len(f.project_citations) >= 1
            assert f.citation_verified is True

    # 2. Mutated stress-test review: 5 FAIL, 3 INSUFFICIENT_EVIDENCE, 22 PASS, 6 N/A, 0 SILENT_SKIPS
    mut = run_project_review("proj-omaha-mutated", persist=True, use_scaledown_live=False)
    m_mut = mut["manifest"]
    assert m_mut.requirements_expected == 30
    assert m_mut.requirements_evaluated == 30
    assert m_mut.supported_fail == 5
    assert m_mut.insufficient_evidence == 3
    assert m_mut.supported_pass == 22
    assert m_mut.not_applicable == 6
    assert m_mut.silent_skips == 0

    by_id = {f.requirement_id: f for f in mut["findings"]}
    assert by_id["OMAHA-PV-002"].verdict == "SUPPORTED_FAIL"  # 4.0" base vs 6.0"
    assert by_id["OMAHA-GT-002"].verdict == "SUPPORTED_FAIL" and by_id["OMAHA-GT-002"].cross_document is True
    assert by_id["OMAHA-ADA-001"].verdict == "SUPPORTED_FAIL" and by_id["OMAHA-ADA-001"].visual_evidence_used is True
    assert by_id["OMAHA-ADA-004"].verdict == "SUPPORTED_FAIL" and by_id["OMAHA-ADA-004"].version_conflict is True
    assert by_id["OMAHA-DR-001"].verdict == "SUPPORTED_FAIL"  # 12" pipe vs 15"
    assert by_id["OMAHA-DR-005"].verdict == "INSUFFICIENT_EVIDENCE"  # Missing HGL report
    assert by_id["OMAHA-GN-001"].prompt_injection_blocked is True  # Prompt injection neutralized!


def test_fault_injection_surfaces_unresolved_system_error_without_silent_skip() -> None:
    ensure_seed_data(db)
    fault_run = run_project_review(
        "proj-omaha-mutated",
        simulate_fault_on_requirement_id="OMAHA-GN-002",
        persist=True,
        use_scaledown_live=False,
    )
    manifest = fault_run["manifest"]
    assert manifest.silent_skips == 0
    assert manifest.unresolved_system_error == 1
    by_id = {f.requirement_id: f for f in fault_run["findings"]}
    assert by_id["OMAHA-GN-002"].verdict == "UNRESOLVED_SYSTEM_ERROR"
    assert by_id["OMAHA-GN-002"].evidence_status == "System Unresolved"


def test_router_handlers_and_review_learning_loop() -> None:
    ensure_seed_data(db)

    jurs = jurisdictions.list_jurisdictions()
    assert len(jurs) >= 1
    assert jurs[0]["id"] == "omaha-ne"

    compiled = compile_jurisdiction_documents("omaha-ne", "2024", allow_live_scaledown=False)
    assert compiled["total_compiled"] >= 36

    diff = compute_version_diff("omaha-ne", "2019", "2024")
    assert diff["modified_requirements_count"] == 4

    new_proj = projects.create_project(
        CreateProjectRequest(
            name="Dodge Bus Rapid Transit — 60% Package",
            description="Test created project",
        )
    )
    assert new_proj["id"].startswith("proj-")

    rev_out = projects.trigger_project_review(
        "proj-omaha-mutated",
        RunReviewRequest(use_scaledown_live=False),
    )
    rev_id = rev_out["review_id"]
    cov = reviews.get_review_coverage(rev_id)
    assert cov["coverage_assertion_passed"] is True

    traces = reviews.get_review_trace(rev_id, requirement_id="OMAHA-ADA-001")
    assert "OMAHA-ADA-001" in traces
    assert traces["OMAHA-ADA-001"]["applicability_decision"] == "APPLICABLE"

    first_finding_id = rev_out["findings"][0].finding_id
    fb = reviews.record_engineer_feedback(
        rev_id,
        first_finding_id,
        EngineerFeedbackRequest(
            decision="OVERRIDDEN_PASS",
            reason="Approved historic ROW field variance memo #2026-19.",
            failure_category="interpretation_error",
        ),
    )
    assert fb["promoted_to_regression_suite"] is True
    sd_status = settings_router.get_scaledown_status()
    assert sd_status["regression_cases_captured"] >= 1


def test_reproducible_eval_suite_outputs_artifacts(tmp_path: Path) -> None:
    res = run_evaluation_suite(suite="omaha_demo_v1", output_root=tmp_path)
    assert len(res.per_case_results) == 50
    assert len(res.failure_analysis) == 1  # CASE-050 contextual abstention edge case
    assert all(v["met"] for v in res.target_checks.values())
    assert (tmp_path / "omaha_demo_v1" / "metrics.json").exists()
    assert (tmp_path / "omaha_demo_v1" / "per_case.csv").exists()
    assert (tmp_path / "omaha_demo_v1" / "report.html").exists()


def test_raw_user_uploaded_pdf_review_and_spec_compile(tmp_path: Path) -> None:
    """
    Proves zero fixture hardcoding: creates a brand-new isolated DB, uploads a raw
    consultant PDF built from plain text bytes + a custom Special Provision PDF,
    compiles new rules, and verifies dynamic extraction, violation detection, and abstention.
    """
    isolated_db = Database(tmp_path / "isolated_upload.db")
    ensure_seed_data(isolated_db)

    # 1. Upload a brand-new Special Provision PDF & compile atomic rules dynamically
    spec_doc = pymupdf.open()
    sp_page = spec_doc.new_page(width=612, height=792)
    sp_page.insert_text(
        pymupdf.Point(54, 120),
        "SP-901: SPECIAL PROVISION FOR FIBER CONDUIT BURIAL DEPTH\n"
        "All arterial intelligent transportation fiber conduits shall maintain a minimum burial depth of 36 inches.",
        fontsize=10,
    )
    spec_bytes = spec_doc.tobytes()
    spec_doc.close()

    ingest_uploaded_pdf(
        target_db=isolated_db,
        owner_kind="jurisdiction",
        owner_id="omaha-ne",
        doc_id="jdoc-custom-sp901",
        title="Omaha 2024 Special Provision SP-901",
        doc_category="special_provisions",
        pdf_bytes=spec_bytes,
        version="2024",
    )
    comp_res = compile_jurisdiction_documents(
        "omaha-ne", "2024", allow_live_scaledown=False, target_db=isolated_db
    )
    assert comp_res["newly_compiled"] >= 1
    assert comp_res["total_compiled"] >= 37

    # 2. Create a brand-new blank `custom` project and upload a raw Plan Set PDF
    with isolated_db.session() as conn:
        conn.execute(
            """
            INSERT INTO project_records
            (id, name, description, jurisdiction_id, target_spec_version, review_stage, discipline, road_class, design_speed_mph, has_ada_ramps, has_storm_drainage, variant_label, injected_mutations_json, created_at)
            VALUES ('proj-raw-upload', 'Uploaded Dodge St Plans', 'Raw upload test', 'omaha-ne', '2024', '60-percent', 'roadway', 'arterial', 40, 1, 1, 'custom', '[]', ?)
            """,
            (utc_now_iso(),),
        )

    plan_doc = pymupdf.open()
    pg = plan_doc.new_page(width=792, height=612)
    pg.insert_textbox(
        pymupdf.Rect(50, 80, 720, 500),
        "SHEET C-201 — UPLOADED CONSULTANT PLAN\n"
        "Governing Standards: 2024 City of Omaha Standard Specifications. Datum: NAVD88.\n"
        "Contractor shall notify Nebraska811 One-Call 48 hours prior to excavation.\n"
        "Typical Section: 9.5\" Portland Cement Concrete slab (4000 psi) over 5.0\" crushed aggregate base.\n"
        "ADA Curb Ramp running slope = 7.2% max; ramp cross slope = 1.6%.",
        fontsize=10,
    )
    raw_plan_bytes = plan_doc.tobytes()
    plan_doc.close()

    up_meta = ingest_uploaded_pdf(
        target_db=isolated_db,
        owner_kind="project",
        owner_id="proj-raw-upload",
        doc_id="raw-plan-01",
        title="Uploaded Consultant Plan C-201",
        doc_category="plan_set",
        pdf_bytes=raw_plan_bytes,
    )
    assert up_meta["blocks_indexed"] >= 1

    rev = run_project_review(
        "proj-raw-upload",
        use_scaledown_live=False,
        persist=True,
        target_db=isolated_db,
    )
    assert rev["manifest"].silent_skips == 0
    by_id = {f.requirement_id: f for f in rev["findings"]}
    assert by_id["OMAHA-PV-001"].verdict == "SUPPORTED_PASS"  # 9.5" >= 9.0"
    assert by_id["OMAHA-PV-002"].verdict == "SUPPORTED_FAIL"  # 5.0" < 6.0" aggregate base!
    assert by_id["OMAHA-PV-002"].project_citations[0].bbox is not None
    assert by_id["OMAHA-ADA-001"].verdict == "SUPPORTED_PASS"  # 7.2% <= 8.33%
    assert by_id["OMAHA-DR-005"].verdict == "INSUFFICIENT_EVIDENCE"  # Drainage HGL report omitted

