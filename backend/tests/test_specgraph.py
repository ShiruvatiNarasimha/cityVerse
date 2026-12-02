from __future__ import annotations

from pathlib import Path

import pymupdf

from app.specgraph.corpora_fixtures import ensure_specgraph_seed
from app.specgraph.engine import (
    compare_editions,
    ingest_specgraph_corpus_pdf,
    review_change_event,
    run_project_regression_impact,
)
from app.storage import Database
from evals.specgraph_benchmark import run_specgraph_evaluation


def test_specgraph_omaha_700_23_to_700_02_and_lincoln_transfer(tmp_path: Path) -> None:
    store = Database(tmp_path / "sg_test.db")
    ensure_specgraph_seed(store)

    omaha = compare_editions("omaha-ne", "2020", "2024", persist=True, target_db=store)
    assert omaha["summary"]["material_changes"] >= 9

    by_sec = {c["section_id"]: c for c in omaha["changes"]}
    tap = by_sec["701.04"]
    assert tap["change_type"] == "REFERENCE_RETARGETED"
    assert "700-23" in tap["structured_diff"]["previous_dependency"]
    assert "700-02" in tap["structured_diff"]["current_dependency"]
    # Discovered graph counts from sg_graph_edges (not hardcoded!)
    assert tap["impact"]["dependent_requirement_nodes_count"] == 3
    assert tap["impact"]["automated_checks_impacted_count"] == 2
    assert tap["impact"]["stale_templates_count"] == 1

    # Hard negatives properly suppressed as non-material
    assert by_sec["105.08"]["change_type"] == "WORDING_ONLY" and by_sec["105.08"]["material"] is False
    assert by_sec["205.03"]["change_type"] == "UNCHANGED" and by_sec["205.03"]["material"] is False
    assert by_sec["408.11"]["decision"] == "NEEDS_ENGINEER_REVIEW"

    # Reviewer confirmation workflow
    reviewed = review_change_event(tap["id"], "CONFIRMED_MIGRATION", notes="Verified Omaha 2024 comment memo.", target_db=store)
    assert reviewed["review_state"] == "confirmed"

    # Lincoln 2020 -> 2026 + Special Provision SP-14 generalization
    lincoln = compare_editions("lincoln-ne", "2020", "2026", persist=True, target_db=store)
    l_sec = {c["section_id"]: c for c in lincoln["changes"]}
    assert l_sec["CH5-5.02"]["change_type"] == "EXCEPTION_ADDED"
    assert l_sec["CH4-4.11"]["change_type"] == "REFERENCE_RETARGETED"
    assert l_sec["CH7-7.06"]["material"] is False  # Lincoln Plan 700-02 collision guard!

    # Custom uploaded edition PDF extraction
    pdf = pymupdf.open()
    p = pdf.new_page()
    p.insert_text(pymupdf.Point(50, 100), "Section 910.04: Fiber pull boxes shall maintain a minimum cover of 30 inches.")
    up = ingest_specgraph_corpus_pdf("corpus-omaha-2024", pdf.tobytes(), "Uploaded Addendum", target_db=store)
    pdf.close()
    assert up["requirements_extracted"] >= 1


def test_specgraph_80_pair_benchmark_and_project_regression(tmp_path: Path) -> None:
    store = Database(tmp_path / "sg_eval.db")
    from app.pipeline.ingestion import ensure_seed_data

    ensure_seed_data(store)
    ensure_specgraph_seed(store)
    diff = compare_editions("omaha-ne", "2020", "2024", persist=True, target_db=store)
    reg = run_project_regression_impact("proj-omaha-mutated", diff["run_id"], target_db=store)
    assert reg["total_checks_requiring_rerun"] >= 5
    assert "C-201" in reg["sheets_affected"]

    eval_res = run_specgraph_evaluation("nebraska_ci_v1", output_root=tmp_path, target_db=store)
    assert len(eval_res.baselines) == 6
    assert sum(j.pairs_count for j in eval_res.jurisdiction_transfer) == 80
    assert all(t["met"] for t in eval_res.engineering_targets.values())
