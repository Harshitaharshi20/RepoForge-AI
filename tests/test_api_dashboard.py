"""API endpoint, real-artifact aggregation, safety guard, and concurrency tests for apps.api."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_app
from apps.api.runner import ConcurrentRunError
from apps.api.runner import FactoryExecutionManager
from apps.api.runner import StartFactoryRunRequest


def test_dashboard_read_endpoints_serve_real_verified_metrics() -> None:
    client = TestClient(create_app())

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ov = client.get("/api/overview")
    assert ov.status_code == 200
    data = ov.json()
    m = data["metrics"]
    assert m["verified_benchmarks"] == 5
    assert m["passing_feature_test_cases"] == 89
    assert m["mutants_detected"] == 9
    assert m["tracked_repository_files"] == 179
    assert m["unchanged_tracked_files"] == 179
    assert m["direct_docker_verified_count"] == 5
    assert m["harbor_runtime_verified_count"] == 0
    assert data["integrity"]["integrity_verified"] is True

    intel = client.get("/api/intel").json()
    assert intel["summary"]["tracked_files"] == 179
    assert intel["summary"]["source_modules"] == 17
    assert intel["summary"]["indexed_symbols"] == 684

    demand = client.get("/api/demand").json()
    assert demand["total_unique_issues"] > 0

    assess = client.get("/api/assessment").json()
    assert assess["hardened_v1_1"]["counts"]["eligible"] == 2
    assert assess["baseline_v1_0"]["counts"]["eligible"] == 4

    bms = client.get("/api/benchmarks").json()
    assert bms["count"] == 5
    assert {b["issue_number"] for b in bms["benchmarks"]} == {3022, 2683, 1428, 3788, 2679}
    assert all(b["direct_docker_verified"] is True for b in bms["benchmarks"])
    assert all(b["harbor_runtime_verified"] is False for b in bms["benchmarks"])

    detail = client.get("/api/benchmarks/2679").json()
    assert detail["issue_number"] == 2679
    assert detail["oracle"]["counts"]["passed"] == 2

    dl = client.get("/api/benchmarks/2679/download")
    assert dl.status_code == 200
    assert dl.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(dl.content)) as zf:
        names = zf.namelist()
        assert any(name.endswith("instruction.md") for name in names)

    rej = client.get("/api/rejected").json()
    assert rej["runtime_regression_rejections"][0]["issue_number"] == 2992
    assert any(item["issue_number"] == 3077 for item in rej["demand_and_assessment_exclusions"])

    safety = client.get("/api/safety").json()
    assert safety["integrity"]["actual_head"] == "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
    assert safety["live_ai_evidence"]["live_repair_failure"]["attempts"] == 3
    assert "503" in safety["live_ai_evidence"]["live_repair_failure"]["error_message"]

    spec_b09 = client.get("/api/specifications/b09d3beac6de")
    assert spec_b09.status_code == 200
    assert spec_b09.json()["specification"]["generation_status"] == "review_required"

    runs = client.get("/api/runs").json()
    assert any(r["dir_name"] == "factory_live_2679" for r in runs["persisted_runs"])

    root_page = client.get("/")
    assert root_page.status_code == 200
    assert "RepoForge AI" in root_page.text


def test_dashboard_execution_safety_and_concurrency_guards(tmp_path: Path) -> None:
    mgr = FactoryExecutionManager()
    client = TestClient(create_app(manager=mgr))

    # Reject live Gemini run without explicit allow_live / API key
    r_live = client.post(
        "/api/runs",
        json={
            "repo_key": "target/click",
            "issue_numbers": [2679],
            "provider_id": "gemini",
            "model_id": "gemini-3.5-flash-lite",
            "execution_mode": "live",
            "allow_live": False,
        },
    )
    assert r_live.status_code == 400

    # Reject path-traversal run_label or invalid repo_key via schema/validation
    r_bad_label = client.post(
        "/api/runs",
        json={
            "repo_key": "target/click",
            "issue_numbers": [2679],
            "provider_id": "mock",
            "execution_mode": "offline_fixture",
            "run_label": "../escape",
        },
    )
    assert r_bad_label.status_code == 400

    # Reject concurrent factory execution cleanly with 409 Conflict
    from apps.api.runner import ActiveRunSnapshot

    with mgr._lock:
        mgr._current = ActiveRunSnapshot(
            run_key="busy-run",
            status="running",
            started_at=1.0,
            output_dir="artifacts/factory_runs/busy-run",
            provider_id="mock",
            model_id="mock-factory-v1",
            execution_mode="offline_fixture",
            issue_numbers=[2679],
        )
    r_busy = client.post(
        "/api/runs",
        json={
            "repo_key": "target/click",
            "issue_numbers": [2679],
            "provider_id": "mock",
            "execution_mode": "offline_fixture",
            "run_label": "second-run",
        },
    )
    assert r_busy.status_code == 409

    # Reject traversal on GET /api/runs/{run_key}
    r_trav = client.get("/api/runs/%2e%2e")
    assert r_trav.status_code in {400, 404}


def test_dashboard_controlled_run_execution_completes_without_live_network(
    tmp_path: Path, monkeypatch
) -> None:
    from types import SimpleNamespace
    from repoforge.factory.models import FactorySummaryReport

    mgr = FactoryExecutionManager(workspace_root=Path.cwd())
    client = TestClient(create_app(manager=mgr))

    def _fake_run_factory(cfg, *, workspace_root: Path):
        assert cfg.execution_mode == "offline_fixture"
        assert cfg.allow_live is False
        assert cfg.issue_numbers == [2679]
        return SimpleNamespace(
            summary_report=FactorySummaryReport(
                run_id="fake0001",
                repository={"owner": "pallets", "repo": "click"},
                baseline_commit=cfg.expected_head or "",
                provider_id=cfg.provider_id,
                model_id=cfg.model_id,
                execution_mode=cfg.execution_mode,
                integrity_verified=True,
                state_counts={"packaged": 1, "total": 1},
            )
        )

    monkeypatch.setattr("apps.api.runner.run_factory", _fake_run_factory)
    # Use synchronous execution by temporarily patching start with background=False
    orig_start = mgr.start
    monkeypatch.setattr(mgr, "start", lambda req, background=True: orig_start(req, background=False))

    resp = client.post(
        "/api/runs",
        json={
            "repo_key": "target/click",
            "issue_numbers": [2679],
            "provider_id": "mock",
            "model_id": "mock-factory-v1",
            "execution_mode": "offline_fixture",
            "run_label": "api-test-offline-2679",
        },
    )
    assert resp.status_code == 202
    body = resp.json()
    assert body["accepted"] is True
    assert body["run"]["status"] == "completed"
    assert body["run"]["summary"]["state_counts"]["packaged"] == 1
    assert mgr.status()["is_running"] is False
