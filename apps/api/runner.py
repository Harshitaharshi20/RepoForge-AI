"""Concurrency-guarded, parameter-validated factory run manager for RepoForge API."""

from __future__ import annotations

import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from apps.api.artifact_loader import ARTIFACTS_DIR
from apps.api.artifact_loader import PINNED_CLICK_HEAD
from apps.api.artifact_loader import WORKSPACE_ROOT
from apps.api.artifact_loader import list_factory_runs
from repoforge.factory.orchestrator import FactoryConfig
from repoforge.factory.orchestrator import run_factory
from repoforge.factory.providers import check_provider_readiness
from repoforge.intel.errors import RepoForgeError

ALLOWED_REPOS: dict[str, Path] = {
    "target/click": WORKSPACE_ROOT / "target" / "click",
}
_SAFE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")


class StartFactoryRunRequest(BaseModel):
    """Strict request schema for initiating or resuming a bounded factory run."""

    model_config = ConfigDict(extra="forbid")

    repo_key: Literal["target/click"] = "target/click"
    expected_head: str = Field(default=PINNED_CLICK_HEAD, min_length=40, max_length=40)
    issue_numbers: list[int] = Field(default_factory=lambda: [2679], min_length=1, max_length=6)
    provider_id: Literal["mock", "replay", "gemini"] = "mock"
    model_id: str = Field(default="mock-factory-v1", min_length=1, max_length=80)
    execution_mode: Literal["offline_fixture", "replay", "live"] = "offline_fixture"
    allow_live: bool = False
    include_review_required: bool = True
    pause_for_approval: bool = False
    run_label: str | None = Field(default=None, max_length=40)
    max_output_tokens: int = Field(default=8192, ge=256, le=16384)
    verify_timeout: float = Field(default=180.0, ge=5.0, le=600.0)


class ActiveRunSnapshot(BaseModel):
    run_key: str
    status: Literal["running", "completed", "failed", "rejected"]
    started_at: float
    finished_at: float | None = None
    output_dir: str
    provider_id: str
    model_id: str
    execution_mode: str
    issue_numbers: list[int]
    error: str | None = None
    summary: dict[str, Any] | None = None


class FactoryExecutionManager:
    """Thread-safe single-flight runner preventing duplicate concurrent factory jobs."""

    def __init__(self, *, workspace_root: Path = WORKSPACE_ROOT) -> None:
        self._lock = threading.Lock()
        self._workspace_root = workspace_root
        self._current: ActiveRunSnapshot | None = None
        self._history: list[ActiveRunSnapshot] = []

    def status(self) -> dict[str, Any]:
        with self._lock:
            is_running = self._current is not None and self._current.status == "running"
            return {
                "is_running": is_running,
                "active_run": self._current.model_dump(mode="json") if self._current else None,
                "recent_jobs": [j.model_dump(mode="json") for j in self._history[-10:]],
                "persisted_runs": list_factory_runs(),
            }

    def start(self, req: StartFactoryRunRequest, *, background: bool = True) -> ActiveRunSnapshot:
        repo_path = ALLOWED_REPOS.get(req.repo_key)
        if repo_path is None or not repo_path.is_dir():
            raise RepoForgeError(f"Unsupported or missing target repository '{req.repo_key}'.")

        if req.execution_mode == "live" or req.provider_id == "gemini":
            readiness = check_provider_readiness(
                provider_id=req.provider_id,
                model_id=req.model_id,
                execution_mode=req.execution_mode,
                allow_live=req.allow_live,
                env=os.environ,
            )
            if not readiness.ready:
                raise RepoForgeError(
                    readiness.blocking_reason or "Live mode requires explicit authorization and server GEMINI_API_KEY."
                )

        if req.provider_id == "mock" and req.execution_mode != "offline_fixture":
            raise RepoForgeError("Mock provider only supports execution_mode='offline_fixture'.")
        if req.provider_id == "replay" and req.execution_mode != "replay":
            raise RepoForgeError("Replay provider requires execution_mode='replay'.")

        for num in req.issue_numbers:
            if num <= 0:
                raise RepoForgeError(f"Invalid GitHub issue number: {num}")
            if req.execution_mode == "offline_fixture":
                fixture_dir = self._workspace_root / "fixtures" / "milestone6" / str(num)
                if not fixture_dir.is_dir():
                    raise RepoForgeError(
                        f"Offline fixture mode requires existing fixtures under 'fixtures/milestone6/{num}'."
                    )

        raw_slug = (req.run_label or f"ui-{req.execution_mode}-{uuid.uuid4().hex[:8]}").lower()
        if not _SAFE_SLUG_RE.match(raw_slug):
            raise RepoForgeError(
                "Invalid run_label: use lowercase letters, digits, '-' or '_' (max 41 chars)."
            )
        out_dir = self._workspace_root / "artifacts" / "factory_runs" / raw_slug
        if out_dir.exists():
            raise RepoForgeError(f"Run output directory 'artifacts/factory_runs/{raw_slug}' already exists.")

        # Bind approved contracts explicitly when available under fixtures/milestone6/<issue>/contract.json
        contracts_map: dict[int, Path] = {}
        for num in req.issue_numbers:
            cpath = self._workspace_root / "fixtures" / "milestone6" / str(num) / "contract.json"
            if cpath.is_file():
                contracts_map[num] = cpath

        assessment_dir = (
            self._workspace_root / "artifacts" / "assessment"
            if req.execution_mode == "offline_fixture"
            else None
        )
        cfg = FactoryConfig(
            repo_path=repo_path,
            expected_head=req.expected_head,
            issue_numbers=list(req.issue_numbers),
            provider_id=req.provider_id,
            model_id=req.model_id,
            execution_mode=req.execution_mode,
            allow_live=req.allow_live,
            output_dir=out_dir,
            repo_index_path=self._workspace_root / "artifacts" / "repo_index.json",
            snapshot_paths=[
                self._workspace_root / "artifacts" / "demand" / "github_snapshot.json",
                self._workspace_root / "artifacts" / "demand_search_open" / "github_snapshot.json",
            ],
            assessment_dir=assessment_dir,
            include_review_required=req.include_review_required,
            pause_for_approval=req.pause_for_approval,
            design_decisions_by_issue=contracts_map,
            fixtures_dir=(
                self._workspace_root / "fixtures" / "milestone6"
                if req.execution_mode == "offline_fixture"
                else None
            ),
            replay_root=(
                self._workspace_root / "artifacts" / "tasks_live_v1_2"
                if req.execution_mode == "replay"
                else None
            ),
            max_output_tokens=req.max_output_tokens,
            verify_timeout=req.verify_timeout,
        )

        with self._lock:
            if self._current is not None and self._current.status == "running":
                raise ConcurrentRunError("Another factory run is already executing; wait for completion.")
            snap = ActiveRunSnapshot(
                run_key=raw_slug,
                status="running",
                started_at=time.time(),
                output_dir=f"artifacts/factory_runs/{raw_slug}",
                provider_id=req.provider_id,
                model_id=req.model_id,
                execution_mode=req.execution_mode,
                issue_numbers=list(req.issue_numbers),
            )
            self._current = snap

        def _execute() -> None:
            try:
                res = run_factory(cfg, workspace_root=self._workspace_root)
                with self._lock:
                    if self._current and self._current.run_key == raw_slug:
                        self._current.status = "completed"
                        self._current.finished_at = time.time()
                        self._current.summary = res.summary_report.model_dump(mode="json")
                        self._history.append(self._current.model_copy(deep=True))
            except Exception as exc:  # noqa: BLE001
                with self._lock:
                    if self._current and self._current.run_key == raw_slug:
                        self._current.status = "failed"
                        self._current.finished_at = time.time()
                        self._current.error = str(exc)
                        self._history.append(self._current.model_copy(deep=True))

        if background:
            thread = threading.Thread(target=_execute, name=f"repoforge-factory-{raw_slug}", daemon=True)
            thread.start()
        else:
            _execute()

        with self._lock:
            return self._current.model_copy(deep=True)  # type: ignore[union-attr]


class ConcurrentRunError(RepoForgeError):
    """Raised when a caller attempts to launch a concurrent factory run."""
