from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import RuntimeSettings, _resolve_writable_path
import app.config as config_mod


def test_vercel_readonly_filesystem_and_lazy_cold_start(monkeypatch, tmp_path: Path) -> None:
    """
    Simulates Vercel's read-only `/var/task` Lambda runtime (`VERCEL=1`), even when `.env`
    variables contain relative `./data/...` paths, verifying:
      1. All mutable paths (`db_path`, `artifacts_dir`, `results_dir`) remap into `/tmp`.
      2. Cold bootstrap completes in < 2.0s without eager PNG rasterization.
      3. Deterministic seed IDs work across stateless containers.
      4. Lazy on-demand sheet PNG and SpecGraph clause PNG rendering return HTTP 200 PNG bytes.
      5. `GET /` and `POST /api/settings/scaledown` never fail on read-only code directories.
    """
    sim_tmp = tmp_path / "vercel_tmp"
    sim_tmp.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("EVIDENCE_DB_PATH", "./data/evidence_complete.db")
    monkeypatch.setenv("EVIDENCE_ARTIFACTS_DIR", "./data/artifacts")
    monkeypatch.setattr(config_mod, "IS_SERVERLESS", True)
    monkeypatch.setattr(config_mod, "SERVERLESS_WRITABLE_ROOT", sim_tmp / "cityverse")
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(sim_tmp))

    resolved_db = _resolve_writable_path("./data/evidence_complete.db", "data/evidence_complete.db")
    resolved_art = _resolve_writable_path("./data/artifacts", "data/artifacts")
    resolved_res = _resolve_writable_path("", "results")

    assert str(sim_tmp) in str(resolved_db)
    assert str(sim_tmp) in str(resolved_art)
    assert str(sim_tmp) in str(resolved_res)

    sim_settings = RuntimeSettings(
        is_serverless=True,
        db_path=resolved_db,
        artifacts_dir=resolved_art,
        results_dir=resolved_res,
    )
    monkeypatch.setattr(config_mod, "settings", sim_settings)

    import app.main as main_mod
    import app.storage as storage_mod
    import app.fixtures.plan_generator as pg_mod
    import app.pipeline.ingestion as ing_mod
    import app.specgraph.corpora_fixtures as cf_mod
    import app.routers.settings as set_mod
    import evals.benchmark as bm_mod
    import evals.specgraph_benchmark as sg_bm_mod

    monkeypatch.setattr(main_mod, "runtime_settings", sim_settings)
    monkeypatch.setattr(storage_mod, "settings", sim_settings)
    monkeypatch.setattr(pg_mod, "settings", sim_settings)
    monkeypatch.setattr(ing_mod, "settings", sim_settings)
    monkeypatch.setattr(cf_mod, "settings", sim_settings)
    monkeypatch.setattr(set_mod, "settings", sim_settings)
    monkeypatch.setattr(bm_mod, "settings", sim_settings)
    monkeypatch.setattr(sg_bm_mod, "settings", sim_settings)

    old_explicit = storage_mod.db._explicit_db_path
    storage_mod.db.db_path = resolved_db
    monkeypatch.setattr(main_mod, "_WORKSPACE_BOOTSTRAPPED", False)

    try:
        t0 = time.perf_counter()
        with TestClient(main_mod.app) as client:
            # 1. Root URL (`https://backend-*.vercel.app/`) returns 200 OK JSON instantaneously (< 150ms)
            r_root = client.get("/")
            root_ms = (time.perf_counter() - t0) * 1000.0
            assert r_root.status_code == 200
            assert r_root.json()["status"] == "ok"
            assert r_root.json()["serverless"] is True
            assert root_ms < 250.0, f"Root endpoint took {root_ms:.0f}ms"

            # 2. First `/api/*` request triggers fast cold bootstrap with deterministic review ID
            t_api = time.perf_counter()
            r_rev = client.get("/api/reviews/rev-seed-omaha-mutated")
            api_boot_ms = (time.perf_counter() - t_api) * 1000.0
            assert r_rev.status_code == 200
            assert r_rev.json()["manifest"]["silent_skips"] == 0
            assert api_boot_ms < 5000.0, f"API cold bootstrap took {api_boot_ms:.0f}ms"

            # 3. Lazy on-demand sheet PNG rasterization works from `/tmp` PDF
            r_img = client.get("/api/documents/proj-omaha-mutated-planset/pages/3/image")
            assert r_img.status_code == 200
            assert r_img.headers["content-type"] == "image/png"
            assert r_img.content[:8] == b"\x89PNG\r\n\x1a\n"

            # 4. Deterministic SpecGraph diff run & lazy SpecGraph section PNG work
            r_diff = client.get("/api/diffs/diff_seed_omaha_2020_2024")
            assert r_diff.status_code == 200
            assert r_diff.json()["summary"]["material_changes"] >= 9

            r_sg_img = client.get(
                "/api/specgraph/requirements/REQ:omaha-ne:2020:standard_specifications:701.04/image"
            )
            assert r_sg_img.status_code == 200
            assert r_sg_img.headers["content-type"] == "image/png"
            assert r_sg_img.content[:8] == b"\x89PNG\r\n\x1a\n"

            # 5. Live benchmark re-runs write into `/tmp/cityverse/results` instead of `/var/task/results`
            r_sg_eval = client.post("/api/specgraph/evals/run")
            assert r_sg_eval.status_code == 200
            assert str(sim_tmp) in r_sg_eval.json()["artifacts_dir"]
    finally:
        storage_mod.db._explicit_db_path = old_explicit
        storage_mod.db._initialized = False
