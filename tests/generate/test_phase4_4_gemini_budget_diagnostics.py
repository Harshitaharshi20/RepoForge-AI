"""Phase 4.4.4.1 offline tests for configurable output token budgets and Gemini response diagnostics."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

from click.testing import CliRunner
import pytest

from repoforge.assess.engine import run_assessment
from repoforge.assess.reporter import write_assessment_json_manifests
from repoforge.cli import main
from repoforge.demand.engine import discover_demand
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint
from repoforge.generate.engine import compute_generation_id
from repoforge.generate.engine import generate_task_specification
from repoforge.generate.errors import GenerationInputError
from repoforge.generate.errors import ProviderError
from repoforge.generate.errors import ReplayMismatchError
from repoforge.generate.models import GenerationMetadata
from repoforge.generate.models import ProviderExecutionMetadata
from repoforge.generate.providers import DEFAULT_MAX_OUTPUT_TOKENS
from repoforge.generate.providers import MAX_ALLOWED_OUTPUT_TOKENS
from repoforge.generate.providers import GeminiHTTPProvider
from repoforge.generate.providers import GenerationRequest
from repoforge.generate.providers import ReplayProvider
from repoforge.generate.providers import inspect_historical_package
from repoforge.generate.providers import validate_max_output_tokens
from repoforge.intel.engine import analyze_repository
from repoforge.intel.reporter import write_repo_index_json


def _sample_req(*, model_id: str = "gemini-3.5-flash-lite", max_output_tokens: int = 4096) -> GenerationRequest:
    return GenerationRequest(
        provider_id="gemini",
        model_id=model_id,
        prompt_version="gen-prompt-v1.2.0",
        context_fingerprint="a" * 64,
        system_prompt="sys",
        user_prompt="usr",
        response_schema={"type": "object"},
        timeout_seconds=10.0,
        max_retries=2,
        max_output_tokens=max_output_tokens,
        max_output_bytes=262_144,
        max_request_bytes=64_000,
    )


def _git(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return res.stdout.strip()


def _mini_repo_pipeline(tmp_path: Path) -> dict[str, Path | str]:
    repo = tmp_path / "budgetpkg"
    (repo / "src" / "budgetpkg").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "budgetpkg"\nversion = "0.1.0"\nrequires-python = ">=3.11"\n',
        encoding="utf-8",
    )
    (repo / "src" / "budgetpkg" / "__init__.py").write_text(
        "def run_msg(s: str) -> str:\n    return s\n",
        encoding="utf-8",
    )
    (repo / "tests" / "test_msg.py").write_text(
        "from budgetpkg import run_msg\n\ndef test_msg() -> None:\n    assert run_msg('x') == 'x'\n",
        encoding="utf-8",
    )
    _git(repo, "init")
    _git(repo, "config", "user.name", "CI")
    _git(repo, "config", "user.email", "ci@example.org")
    _git(repo, "remote", "add", "origin", "https://github.com/acme/budgetpkg.git")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "baseline")
    head = _git(repo, "rev-parse", "HEAD")

    art = tmp_path / "art"
    art.mkdir()
    idx = analyze_repository(repo, expected_head=head)
    idx_path = art / "repo_index.json"
    write_repo_index_json(idx, idx_path)

    raw_issues = [
        {
            "id": 1001,
            "number": 9,
            "html_url": "https://github.com/acme/budgetpkg/issues/9",
            "title": "Support NO_COLOR in budgetpkg.run_msg",
            "body": "Add NO_COLOR support to `budgetpkg.run_msg`.",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "created_at": "2026-10-01T00:00:00Z",
            "updated_at": "2026-10-10T00:00:00Z",
            "comments": 1,
            "reactions": {"total_count": 2, "+1": 2},
        }
    ]
    snap = GitHubSnapshot(
        owner="acme",
        repo="budgetpkg",
        remote_url="https://github.com/acme/budgetpkg.git",
        snapshot_fingerprint=compute_snapshot_fingerprint("acme", "budgetpkg", raw_issues),
        retrieval=RetrievalMetadata(
            retrieved_at="2026-11-01T00:00:00Z",
            api_base_url="https://api.github.com",
            collection_mode="search",
            state_filter="open",
            max_issues=50,
            max_pages=1,
            pages_fetched=1,
            raw_items_received=1,
            pull_requests_excluded=0,
            authenticated=False,
        ),
        raw_issues=raw_issues,
    )
    snap_path = art / "snap.json"
    snap_path.write_text(snap.model_dump_json(indent=2), encoding="utf-8")
    dem = discover_demand(repo, expected_head=head, from_snapshot=snap_path)
    cand_path = art / "candidates.json"
    cand_path.write_text(dem.candidate_manifest.model_dump_json(indent=2), encoding="utf-8")
    assess_res = run_assessment(
        repo,
        expected_head=head,
        repo_index_path=idx_path,
        snapshot_paths=[snap_path],
        candidate_manifest_paths=[cand_path],
        review_manifest_paths=[],
        include_review_required=False,
    )
    write_assessment_json_manifests(
        assess_res,
        novelty_out=art / "novelty.json",
        feasibility_out=art / "feasibility.json",
        impact_out=art / "impact.json",
        eligible_out=art / "eligible.json",
        review_out=art / "assess_review.json",
        excluded_out=art / "excluded.json",
    )
    return {
        "repo": repo,
        "head": head,
        "idx_path": idx_path,
        "snap_path": snap_path,
        "cand_path": cand_path,
        "eligible": art / "eligible.json",
        "novelty": art / "novelty.json",
        "feasibility": art / "feasibility.json",
        "impact": art / "impact.json",
        "candidate_id": "cand-acme-budgetpkg-9",
    }


def test_01_and_09_max_tokens_with_incomplete_json_no_retry_and_no_repair(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "AIzaSyntheticSecretBudget001"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    calls = 0

    def transport(url: str, headers: dict[str, str], body: bytes, timeout: float, max_bytes: int) -> tuple[int, bytes]:
        nonlocal calls
        calls += 1
        envelope = {
            "candidates": [
                {
                    "finishReason": "MAX_TOKENS",
                    "content": {
                        "parts": [{"text": f'{{"task_title": "Truncated token Bearer {secret}'}],
                    },
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 22000,
                "candidatesTokenCount": 4096,
                "totalTokenCount": 26096,
            },
        }
        return 200, json.dumps(envelope).encode("utf-8")

    prov = GeminiHTTPProvider(model_id="gemini-3.5-flash-lite", transport=transport)
    with pytest.raises(ProviderError) as exc_info:
        prov.generate(_sample_req(max_output_tokens=4096))

    assert calls == 1  # No automatic retry for output truncation
    err = exc_info.value
    msg = str(err)
    assert "MAX_TOKENS" in msg
    assert "max_output_tokens=4096" in msg
    assert "incomplete=True" in msg
    assert secret not in msg
    assert err.diagnostic is not None
    assert err.diagnostic.failure_category == "output_truncated"
    assert err.diagnostic.finish_reason == "MAX_TOKENS"
    assert err.diagnostic.response_incomplete is True
    assert err.diagnostic.token_usage["candidatesTokenCount"] == 4096
    assert err.diagnostic.response_fingerprint is not None
    assert secret not in (err.diagnostic.redacted_raw_response_excerpt or "")
    assert "[REDACTED]" in (err.diagnostic.redacted_raw_response_excerpt or "")


def test_02_complete_response_malformed_json_distinguished(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticSecretBudget002")

    def transport(url: str, headers: dict[str, str], body: bytes, timeout: float, max_bytes: int) -> tuple[int, bytes]:
        envelope = {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": '{"task_title": "bad'}]},
                }
            ],
            "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 12, "totalTokenCount": 1012},
        }
        return 200, json.dumps(envelope).encode("utf-8")

    prov = GeminiHTTPProvider(model_id="gemini-3.5-flash-lite", transport=transport)
    with pytest.raises(ProviderError) as exc_info:
        prov.generate(_sample_req(max_output_tokens=8192))

    err = exc_info.value
    assert "complete (finishReason=STOP) but malformed JSON" in str(err)
    assert err.diagnostic is not None
    assert err.diagnostic.failure_category == "malformed_json"
    assert err.diagnostic.finish_reason == "STOP"
    assert err.diagnostic.response_incomplete is False
    assert err.diagnostic.token_usage["totalTokenCount"] == 1012


def test_03_and_04_complete_json_success_and_output_budget_forwarding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticSecretBudget003")
    seen_budgets: list[int] = []

    def make_transport() -> object:
        def transport(url: str, headers: dict[str, str], body: bytes, timeout: float, max_bytes: int) -> tuple[int, bytes]:
            req_json = json.loads(body.decode("utf-8"))
            seen_budgets.append(req_json["generationConfig"]["maxOutputTokens"])
            assert req_json["generationConfig"]["responseMimeType"] == "application/json"
            envelope = {
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": '{"task_title": "Feature Ready"}'}]},
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 500,
                    "candidatesTokenCount": 250,
                    "thoughtsTokenCount": 50,
                    "totalTokenCount": 800,
                },
            }
            return 200, json.dumps(envelope).encode("utf-8")

        return transport

    prov = GeminiHTTPProvider(model_id="gemini-3.5-flash-lite", transport=make_transport())
    for budget in (8192, 16384):
        resp = prov.generate(_sample_req(max_output_tokens=budget))
        assert resp.finish_reason == "STOP"
        assert resp.response_incomplete is False
        assert resp.parsed_payload["task_title"] == "Feature Ready"
        assert resp.token_usage["thoughtsTokenCount"] == 50

    assert seen_budgets == [8192, 16384]


def test_05_invalid_output_token_budget_rejected(tmp_path: Path) -> None:
    for bad in (0, -1, MAX_ALLOWED_OUTPUT_TOKENS + 1, True):
        with pytest.raises(GenerationInputError, match="max-output-tokens"):
            validate_max_output_tokens(bad)  # type: ignore[arg-type]

    prov = GeminiHTTPProvider(model_id="gemini-3.5-flash-lite")
    with pytest.raises(GenerationInputError, match="max-output-tokens"):
        prov.generate(_sample_req(max_output_tokens=MAX_ALLOWED_OUTPUT_TOKENS + 100))

    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "generate",
            "--repo",
            str(tmp_path),
            "--candidate-id",
            "cand-x-1",
            "--snapshot",
            str(tmp_path / "snap.json"),
            "--provider",
            "mock",
            "--mock-response",
            str(tmp_path / "mock.json"),
            "--max-output-tokens",
            "0",
        ],
    )
    assert res.exit_code != 0
    assert "max-output-tokens" in res.output


def test_06_missing_or_unexpected_finish_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticSecretBudget006")

    def transport_missing_fr(url, headers, body, timeout, max_bytes):
        return 200, json.dumps({"candidates": [{"content": {"parts": [{"text": '{"a":1}'}]}}]}).encode("utf-8")

    prov = GeminiHTTPProvider(model_id="gemini-3.5-flash-lite", transport=transport_missing_fr)
    with pytest.raises(ProviderError) as exc1:
        prov.generate(_sample_req())
    assert exc1.value.diagnostic is not None
    assert exc1.value.diagnostic.failure_category == "missing_finish_reason"

    def transport_unexpected_fr(url, headers, body, timeout, max_bytes):
        return 200, json.dumps(
            {"candidates": [{"finishReason": "OTHER", "content": {"parts": [{"text": '{"a":1}'}]}}]}
        ).encode("utf-8")

    prov2 = GeminiHTTPProvider(model_id="gemini-3.5-flash-lite", transport=transport_unexpected_fr)
    with pytest.raises(ProviderError) as exc2:
        prov2.generate(_sample_req())
    assert exc2.value.diagnostic is not None
    assert exc2.value.diagnostic.failure_category == "unexpected_finish_reason"
    assert exc2.value.diagnostic.finish_reason == "OTHER"


def test_07_safety_blocked_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyntheticSecretBudget007")

    def transport_cand_safety(url, headers, body, timeout, max_bytes):
        return 200, json.dumps(
            {
                "candidates": [{"finishReason": "SAFETY"}],
                "usageMetadata": {"promptTokenCount": 500, "totalTokenCount": 500},
            }
        ).encode("utf-8")

    prov = GeminiHTTPProvider(model_id="gemini-3.5-flash-lite", transport=transport_cand_safety)
    with pytest.raises(ProviderError) as exc1:
        prov.generate(_sample_req())
    assert exc1.value.diagnostic is not None
    assert exc1.value.diagnostic.failure_category == "safety_blocked"
    assert exc1.value.diagnostic.finish_reason == "SAFETY"

    def transport_prompt_block(url, headers, body, timeout, max_bytes):
        return 200, json.dumps({"promptFeedback": {"blockReason": "PROHIBITED_CONTENT"}}).encode("utf-8")

    prov2 = GeminiHTTPProvider(model_id="gemini-3.5-flash-lite", transport=transport_prompt_block)
    with pytest.raises(ProviderError) as exc2:
        prov2.generate(_sample_req())
    assert exc2.value.diagnostic is not None
    assert exc2.value.diagnostic.failure_category == "safety_blocked"
    assert exc2.value.diagnostic.finish_reason == "PROHIBITED_CONTENT"


def test_08_and_10_cli_failed_generation_redacts_secrets_and_writes_no_complete_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fx = _mini_repo_pipeline(tmp_path)
    secret = "AIzaSyntheticCLISecretRedactionTest999"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.chdir(tmp_path)

    def mock_gemini_factory(*, model_id: str) -> GeminiHTTPProvider:
        def transport(url, headers, body, timeout, max_bytes):
            env = {
                "candidates": [
                    {
                        "finishReason": "MAX_TOKENS",
                        "content": {"parts": [{"text": f'{{"partial":"Bearer {secret}'}]},
                    }
                ],
                "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 8192, "totalTokenCount": 9092},
            }
            return 200, json.dumps(env).encode("utf-8")

        return GeminiHTTPProvider(model_id=model_id, transport=transport)

    monkeypatch.setattr("repoforge.cli.GeminiHTTPProvider", mock_gemini_factory)
    out_root = tmp_path / "artifacts" / "live_failed"
    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "generate",
            "--repo",
            str(fx["repo"]),
            "--expected-head",
            str(fx["head"]),
            "--candidate-id",
            str(fx["candidate_id"]),
            "--repo-index",
            str(fx["idx_path"]),
            "--snapshot",
            str(fx["snap_path"]),
            "--eligible",
            str(fx["eligible"]),
            "--novelty",
            str(fx["novelty"]),
            "--feasibility",
            str(fx["feasibility"]),
            "--impact",
            str(fx["impact"]),
            "--demand-manifest",
            str(fx["cand_path"]),
            "--provider",
            "gemini",
            "--model",
            "gemini-3.5-flash-lite",
            "--max-output-tokens",
            "8192",
            "--output-root",
            str(out_root),
            "--allow-live",
        ],
    )
    assert res.exit_code != 0
    assert secret not in res.output
    assert "MAX_TOKENS" in res.output
    # No COMPLETE.json or completed task package exists
    assert list(out_root.rglob("COMPLETE.json")) == []
    assert list(out_root.rglob("task_spec.json")) == []
    # Separate redacted failure diagnostic file created cleanly
    diag_files = list((out_root / "_failed_diagnostics").rglob("*.failure.json"))
    assert len(diag_files) == 1
    diag_txt = diag_files[0].read_text(encoding="utf-8")
    assert secret not in diag_txt
    assert "[REDACTED]" in diag_txt
    diag_json = json.loads(diag_txt)
    assert diag_json["failure_category"] == "output_truncated"
    assert diag_json["finish_reason"] == "MAX_TOKENS"
    assert diag_json["max_output_tokens"] == 8192
    assert diag_json["token_usage"]["candidatesTokenCount"] == 8192


def test_11_output_budget_fingerprint_and_replay_enforcement(tmp_path: Path) -> None:
    id_4096 = compute_generation_id(
        task_id="task-acme-budgetpkg-9",
        baseline_head_sha="a" * 40,
        input_artifact_fingerprints={"k": "1" * 64},
        prompt_version="gen-prompt-v1.2.0",
        provider_id="gemini",
        model_id="gemini-3.5-flash-lite",
        max_output_tokens=DEFAULT_MAX_OUTPUT_TOKENS,
    )
    id_8192 = compute_generation_id(
        task_id="task-acme-budgetpkg-9",
        baseline_head_sha="a" * 40,
        input_artifact_fingerprints={"k": "1" * 64},
        prompt_version="gen-prompt-v1.2.0",
        provider_id="gemini",
        model_id="gemini-3.5-flash-lite",
        max_output_tokens=8192,
    )
    assert id_4096 != id_8192

    import hashlib

    raw_txt = '{"task_title":"Ok"}'
    meta = GenerationMetadata(
        task_id="task-acme-budgetpkg-9",
        generation_id=id_8192,
        candidate_id="cand-acme-budgetpkg-9",
        baseline_head_sha="a" * 40,
        prompt_version="gen-prompt-v1.2.0",
        context_fingerprint="a" * 64,
        input_artifact_fingerprints={"k": "1" * 64},
        provider_id="gemini",
        model_id="gemini-3.5-flash-lite",
        generation_config={"max_output_tokens": 8192, "temperature": 0.0},
        recorded_response_fingerprint=hashlib.sha256(raw_txt.encode("utf-8")).hexdigest(),
        redacted_raw_response=raw_txt,
        validation_passed=True,
        final_disposition="review_required",
        execution_metadata=ProviderExecutionMetadata(
            mode_label="live",
            finish_reason="STOP",
            response_incomplete=False,
        ),
    )
    meta_path = tmp_path / "generation_metadata.json"
    meta_path.write_text(meta.model_dump_json(indent=2), encoding="utf-8")

    rp = ReplayProvider(meta_path)
    ok = rp.generate(_sample_req(max_output_tokens=8192))
    assert ok.finish_reason == "STOP"
    assert ok.response_incomplete is False

    with pytest.raises(ReplayMismatchError, match="max_output_tokens mismatch"):
        rp.generate(_sample_req(max_output_tokens=4096))


def test_12_historical_packages_remain_readable() -> None:
    for pkg_rel, expected_ver in [
        ("artifacts/tasks/task-pallets-click-3022/a6279a2e65d2", "1.0.0"),
        ("artifacts/tasks/task-pallets-click-3022/2a5f21541310", "1.1.0"),
        ("artifacts/tasks_live/task-pallets-click-3022/82aa1a63f95d", "1.1.0"),
    ]:
        p = Path(pkg_rel)
        if not (p / "generation_metadata.json").is_file():
            pytest.skip(f"Historical package {pkg_rel} not present")
        info = inspect_historical_package(p)
        assert info["schema_version"] == expected_ver
        assert info["requires_historical_checkout_for_replay"] is True
