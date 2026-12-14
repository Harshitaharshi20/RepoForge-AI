"""Lightweight FastAPI dashboard backend wrapping RepoForge engines and verified artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from apps.api.artifact_loader import WORKSPACE_ROOT
from apps.api.artifact_loader import build_benchmark_zip_bytes
from apps.api.artifact_loader import get_assessment_summary
from apps.api.artifact_loader import get_benchmark_detail
from apps.api.artifact_loader import get_demand_explorer
from apps.api.artifact_loader import get_factory_run_detail
from apps.api.artifact_loader import get_live_ai_evidence
from apps.api.artifact_loader import get_overview_payload
from apps.api.artifact_loader import get_provider_readiness_summary
from apps.api.artifact_loader import get_rejected_challenges
from apps.api.artifact_loader import get_repo_intel
from apps.api.artifact_loader import get_repository_integrity
from apps.api.artifact_loader import get_specification_detail
from apps.api.artifact_loader import get_verified_benchmarks
from apps.api.runner import ConcurrentRunError
from apps.api.runner import FactoryExecutionManager
from apps.api.runner import StartFactoryRunRequest
from repoforge.intel.errors import RepoForgeError


def create_app(*, manager: FactoryExecutionManager | None = None) -> FastAPI:
    app = FastAPI(
        title="RepoForge AI Dashboard API",
        version="1.0.0",
        description="Read-only artifact explorer & controlled task factory execution API.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:4173",
            "http://localhost:4173",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    run_manager = manager or FactoryExecutionManager(workspace_root=WORKSPACE_ROOT)
    app.state.run_manager = run_manager

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "service": "repoforge-api"}

    @app.get("/api/overview")
    def overview() -> dict[str, Any]:
        return get_overview_payload()

    @app.get("/api/intel")
    def repo_intel() -> dict[str, Any]:
        return get_repo_intel()

    @app.get("/api/demand")
    def demand() -> dict[str, Any]:
        return get_demand_explorer()

    @app.get("/api/assessment")
    def assessment() -> dict[str, Any]:
        return get_assessment_summary()

    @app.get("/api/benchmarks")
    def benchmarks() -> dict[str, Any]:
        items = get_verified_benchmarks()
        return {"count": len(items), "benchmarks": items}

    @app.get("/api/benchmarks/{issue_number}")
    def benchmark_detail(issue_number: int) -> dict[str, Any]:
        detail = get_benchmark_detail(issue_number)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Verified benchmark #{issue_number} not found.")
        return detail

    @app.get("/api/benchmarks/{issue_number}/download")
    def benchmark_download(issue_number: int) -> Response:
        pkg = build_benchmark_zip_bytes(issue_number)
        if pkg is None:
            raise HTTPException(status_code=404, detail=f"Harbor benchmark archive #{issue_number} not found.")
        data, filename = pkg
        return Response(
            content=data,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/specifications/{generation_id}")
    def specification_detail(generation_id: str) -> dict[str, Any]:
        spec = get_specification_detail(generation_id)
        if spec is None:
            raise HTTPException(status_code=404, detail=f"Specification package '{generation_id}' not found.")
        return spec

    @app.get("/api/rejected")
    def rejected() -> dict[str, Any]:
        return get_rejected_challenges()

    @app.get("/api/safety")
    def safety() -> dict[str, Any]:
        return {
            "integrity": get_repository_integrity(),
            "provider_readiness": get_provider_readiness_summary(),
            "live_ai_evidence": get_live_ai_evidence(),
        }

    @app.get("/api/providers/readiness")
    def provider_readiness() -> dict[str, Any]:
        return get_provider_readiness_summary()

    @app.get("/api/runs")
    def runs() -> dict[str, Any]:
        return run_manager.status()

    @app.get("/api/runs/{run_key}")
    def run_detail(run_key: str) -> dict[str, Any]:
        if ".." in run_key or "/" in run_key or "\\" in run_key:
            raise HTTPException(status_code=400, detail="Invalid run identifier.")
        detail = get_factory_run_detail(run_key)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Factory run '{run_key}' not found.")
        return detail

    @app.post("/api/runs", status_code=202)
    def start_run(req: StartFactoryRunRequest) -> dict[str, Any]:
        try:
            snap = run_manager.start(req, background=True)
            return {"accepted": True, "run": snap.model_dump(mode="json")}
        except ConcurrentRunError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except RepoForgeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    dist_dir = WORKSPACE_ROOT / "apps" / "web" / "dist"
    if dist_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="dashboard-static")

    return app


app = create_app()
