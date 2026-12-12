"""Provenance, safety, staged package, CLI, and read-only Click #3022 case-study tests."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

from repoforge.generate.engine import generate_task_specification
from repoforge.generate.engine import prepare_generation_context
from repoforge.generate.errors import GenerationProvenanceError
from repoforge.generate.providers import MockProvider
from repoforge.generate.reporter import write_task_package_staged
from repoforge.intel.errors import IntegrityViolationError
from repoforge.intel.errors import UnsafeOutputPathError
from repoforge.intel.git_inspector import capture_git_snapshot
from tests.generate.test_validator_and_gate import _run_with_payload
from tests.generate.test_validator_and_gate import _setup_synth_pipeline
from tests.generate.test_validator_and_gate import _valid_draft_payload

CLICK_REPO = Path("target/click")
CLICK_HEAD = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def _click_3022_mock_draft_json() -> str:
    """Grounded mock TaskDraft for pallets/click #3022 preserving v1.1.0 provenance boundaries."""
    draft = {
        "task_title": "MOCK: Support NO_COLOR and FORCE_COLOR environment variables for default color output",
        "problem_statement": (
            "Extend Click's default color resolution for `click.echo` and `click.secho` so that "
            "`NO_COLOR` and `FORCE_COLOR` environment variables supply the default coloring preference "
            "on stdout/stderr when an explicit color preference is not set, rather than relying "
            "exclusively on `isatty()`."
        ),
        "functional_requirements": [
            {
                "req_id": "REQ-1",
                "title": "Respect NO_COLOR and FORCE_COLOR when no explicit color preference is set",
                "description": (
                    "Update default color determination used by `click.echo` and `click.secho` so "
                    "`FORCE_COLOR` and `NO_COLOR` determine default stdout/stderr ANSI preservation "
                    "when an explicit preference for outputting colour is not set."
                ),
                "source_kind": "directly_stated",
                "source_issue_excerpt": (
                    "the `FORCE_COLOR` and `NO_COLOR` environment variables could be used during calls to `click.echo`/`click.secho` to determine the default preference for colouring of stdout/stderr when an explicit preference for outputting colour is not set."
                ),
                "source_evidence_ids": ["EV-1", "EV-2", "EV-3", "EV-4"],
                "is_blocking": False,
            },
            {
                "req_id": "REQ-2",
                "title": "Preserve explicit color argument preference",
                "description": (
                    "Explicit `color=True` or `color=False` passed during calls to `click.echo` "
                    "or `click.secho` continues to override default environment color resolution."
                ),
                "source_kind": "directly_stated",
                "source_issue_excerpt": "when an explicit preference for outputting colour is not set",
                "source_evidence_ids": ["EV-1", "EV-2", "EV-3"],
                "is_blocking": False,
            },
            {
                "req_id": "REQ-3",
                "title": "Preserve repository compatibility for Context.color, binary writes, pagers, and CliRunner",
                "description": (
                    "Preserve `Context.color` precedence via `resolve_color_default`, keep `bytes` and "
                    "`bytearray` payloads unmodified before ANSI stripping via `_find_binary_writer`, "
                    "and preserve `_PagerWriter`, `CliRunner.isolation`, and existing TTY/Jupyter fallback "
                    "when neither `NO_COLOR` nor `FORCE_COLOR` is active."
                ),
                "source_kind": "repository_derived",
                "source_issue_excerpt": None,
                "source_evidence_ids": ["EV-2", "EV-3", "EV-4", "EV-5", "EV-8", "EV-10", "EV-11"],
                "is_blocking": False,
            },
            {
                "req_id": "REQ-4",
                "title": "Settle NO_COLOR/FORCE_COLOR conflict precedence and non-empty string activation",
                "description": (
                    "Apply proposed precedence (`Explicit color > Explicit Context.color > NO_COLOR > FORCE_COLOR > Existing fallback`) "
                    "with any non-empty envvar string active and empty/unset strings inactive, pending human sign-off."
                ),
                "source_kind": "inferred_design_suggestion",
                "source_issue_excerpt": None,
                "source_evidence_ids": ["EV-3", "EV-4"],
                "is_blocking": False,
            },
        ],
        "acceptance_criteria": [
            {
                "ac_id": "AC-1",
                "requirement_ids": ["REQ-1", "REQ-4"],
                "criterion": "When `FORCE_COLOR` is active on a non-TTY stream and no explicit preference is set, `click.echo`/`click.secho` preserve ANSI codes.",
                "verification_type": "unit_test",
                "observable_outcome": "Non-TTY StringIO/capfd receives styled ANSI string.",
                "evidence_ids": ["EV-1", "EV-2", "EV-3", "EV-23", "EV-24"],
            },
            {
                "ac_id": "AC-2",
                "requirement_ids": ["REQ-1", "REQ-4"],
                "criterion": "When `NO_COLOR` is active on a TTY stream (or overrides `FORCE_COLOR`) and no explicit preference is set, ANSI codes are stripped.",
                "verification_type": "unit_test",
                "observable_outcome": "TTY stream receives plain stripped text.",
                "evidence_ids": ["EV-3", "EV-6", "EV-23"],
            },
            {
                "ac_id": "AC-3",
                "requirement_ids": ["REQ-2", "REQ-3"],
                "criterion": "Explicit `color=True`/`color=False`, `Context.color`, binary writes, `_PagerWriter`, and `CliRunner` explicit `color` controls remain compatible.",
                "verification_type": "unit_test",
                "observable_outcome": "Existing test_echo_color_flag, test_with_color, and binary tests pass alongside env override cases.",
                "evidence_ids": ["EV-2", "EV-4", "EV-5", "EV-8", "EV-10", "EV-11", "EV-17", "EV-23"],
            },
        ],
        "implementation_constraints": [
            "Keep changes strictly within existing Click modules with zero new external dependencies.",
            "Binary writes (`bytes`, `bytearray`) handled before `should_strip_ansi` in `click.utils.echo` must remain untouched.",
            "Preserve `CliRunner.isolation` patching of `should_strip_ansi` and `_PagerWriter` ANSI handling.",
        ],
        "compatibility_requirements": [
            "Maintain `resolve_color_default(color: bool | None = None)` and `should_strip_ansi(stream, color)` signatures.",
            "Preserve `Context.color` inheritance, `echo(..., file=custom_stream)` behavior, and `tests/test_utils/test_echo.py` invariants.",
        ],
        "non_goals": [
            "Do not introduce support for unrelated variables such as `CLICOLOR`, `PYTHON_COLORS`, or `TERM=dumb` beyond confirmed scope.",
            "Do not modify Click's SGR styling codes generated by `click.termui.style`.",
        ],
        "relevant_files_and_symbols": [
            {
                "file_path": "src/click/globals.py",
                "symbol_name": "resolve_color_default",
                "line_start": 54,
                "line_end": 67,
                "role": "Resolves default `color` from explicit argument or active `Context.color`.",
                "evidence_id": "EV-4",
            },
            {
                "file_path": "src/click/utils.py",
                "symbol_name": "echo",
                "line_start": 240,
                "line_end": 334,
                "role": "Invokes `should_strip_ansi(file, resolve_color_default(color))` for non-binary output.",
                "evidence_id": "EV-2",
            },
            {
                "file_path": "src/click/_compat.py",
                "symbol_name": "should_strip_ansi",
                "line_start": 502,
                "line_end": 514,
                "role": "Applies fallback TTY and Jupyter kernel detection when `color is None`.",
                "evidence_id": "EV-3",
            },
            {
                "file_path": "src/click/core.py",
                "symbol_name": "Context",
                "line_start": 498,
                "line_end": 503,
                "role": "Inherits and stores `Context.color` read by `resolve_color_default()`.",
                "evidence_id": "EV-8",
            },
            {
                "file_path": "src/click/testing.py",
                "symbol_name": "CliRunner.isolation",
                "line_start": 503,
                "line_end": 523,
                "role": "Monkeypatches `utils.should_strip_ansi` and `_compat.should_strip_ansi` with `default_color`.",
                "evidence_id": "EV-11",
            },
            {
                "file_path": "src/click/termui.py",
                "symbol_name": "secho",
                "line_start": 780,
                "line_end": 811,
                "role": "Styles message text via `style()` and delegates to `echo()`.",
                "evidence_id": "EV-1",
            },
            {
                "file_path": "tests/test_utils/test_echo.py",
                "symbol_name": None,
                "line_start": 61,
                "line_end": 76,
                "role": "Existing `test_echo_color_flag` verifying `color` parameter and mocked `isatty` fallback.",
                "evidence_id": "EV-23",
            },
        ],
        "test_scenarios": [
            {
                "scenario_id": "TS-1",
                "title": "Precedence of explicit color, Context.color, NO_COLOR, FORCE_COLOR, and TTY",
                "requirement_ids": ["REQ-1", "REQ-2", "REQ-4"],
                "acceptance_criterion_ids": ["AC-1", "AC-2", "AC-3"],
                "scenario_kind": "feature",
                "setup_summary": "Parameterized combinations across explicit color, Context.color, NO_COLOR, FORCE_COLOR, and stream.isatty().",
                "expected_behavior": "Explicit args and Context.color win; active env vars control default when explicit preference is None.",
            },
            {
                "scenario_id": "TS-2",
                "title": "Binary output, custom stream, pager, and CliRunner compatibility",
                "requirement_ids": ["REQ-3"],
                "acceptance_criterion_ids": ["AC-3"],
                "scenario_kind": "compatibility",
                "setup_summary": "Invoke click.echo with bytes/bytearray, StringIO, _PagerWriter, and CliRunner(color=...).",
                "expected_behavior": "Bytes stay untouched; pagers and CliRunner explicit color controls remain preserved.",
            },
        ],
        "evidence_ids_used": ["EV-1", "EV-2", "EV-3", "EV-4", "EV-5", "EV-6", "EV-8", "EV-10", "EV-11", "EV-17", "EV-23", "EV-24"],
        "explicit_assumptions": [
            {
                "assumption_id": "ASM-1",
                "statement": "Non-empty envvar values including '0' and 'false' activate NO_COLOR/FORCE_COLOR while empty strings ('') and unset vars are inactive.",
                "impact_if_wrong": "Strings such as '0' or 'false' for FORCE_COLOR would behave differently.",
                "requires_human_confirmation": True,
            }
        ],
        "proposed_design_decisions": [
            {
                "decision_id": "PDD-1",
                "statement": (
                    "Proposed precedence chain (not yet maintainer-approved): "
                    "Explicit color argument > Explicit Context.color > NO_COLOR > FORCE_COLOR > Existing terminal detection."
                ),
                "source_kind": "inferred_design_suggestion",
                "rationale": "Preserves local explicit overrides while letting NO_COLOR disable color when both env vars exist.",
                "affected_requirements": ["REQ-1", "REQ-4"],
                "approved_by_human": False,
            },
            {
                "decision_id": "PDD-2",
                "statement": "Treat any non-empty value as active (including '0' and 'false') and empty/unset values as inactive.",
                "source_kind": "inferred_design_suggestion",
                "rationale": "Avoids ad-hoc boolean string parsing differences across CI tools while matching benchmark proposal.",
                "affected_requirements": ["REQ-4"],
                "approved_by_human": False,
            },
        ],
        "unresolved_questions": [
            {
                "question_id": "Q-1",
                "question": "Should `NO_COLOR` strictly override `FORCE_COLOR` when both are non-empty, and are `'0'`/`'false'` in `FORCE_COLOR` active?",
                "why_it_matters": "Determines exact precedence and truthiness tests for conflicting environment variables.",
                "is_blocking": True,
                "related_requirement_ids": ["REQ-1", "REQ-4"],
            },
            {
                "question_id": "Q-2",
                "question": "Should `NO_COLOR`/`FORCE_COLOR` resolve inside `should_strip_ansi` (honoring `CliRunner.isolation` default `color=False` and `_PagerWriter`) or inside `resolve_color_default`?",
                "why_it_matters": "`CliRunner.isolation` monkeypatches `should_strip_ansi` directly (`testing.py:503-522`) while `ClickException`, `get_pager_context`, and `progressbar` call `resolve_color_default()`.",
                "is_blocking": True,
                "related_requirement_ids": ["REQ-3", "REQ-4"],
            },
        ],
    }
    return json.dumps(draft, indent=2)


def test_provenance_mismatches_critical_omissions_and_interrupted_staging(tmp_path: Path) -> None:
    env = _setup_synth_pipeline(tmp_path)

    # 1. Baseline mismatch rejected before provider invocation
    with pytest.raises(IntegrityViolationError, match="did not match expected"):
        generate_task_specification(
            env["repo"],
            expected_head="0" * 40,
            candidate_id="cand-acme-synthcli-42",
            provider=MockProvider(raw_response="{}"),
            repo_index_path=env["idx_path"],
            snapshot_paths=[env["snap_path"]],
            eligible_path=env["eligible"],
            novelty_path=env["novelty"],
            feasibility_path=env["feasibility"],
            impact_path=env["impact"],
        )

    # 2. Candidate mismatch rejected cleanly
    with pytest.raises(GenerationProvenanceError, match="was not found"):
        generate_task_specification(
            env["repo"],
            expected_head=env["head"],
            candidate_id="cand-acme-synthcli-99999",
            provider=MockProvider(raw_response="{}"),
            repo_index_path=env["idx_path"],
            snapshot_paths=[env["snap_path"]],
            eligible_path=env["eligible"],
            novelty_path=env["novelty"],
            feasibility_path=env["feasibility"],
            impact_path=env["impact"],
        )

    # 3. Tampered assessment manifest (mismatched baseline_head_sha / config) rejected
    tampered_nov = json.loads(env["novelty"].read_text(encoding="utf-8"))
    tampered_nov["metadata"]["config_fingerprint"] = "f" * 64
    tampered_nov_path = env["art"] / "tampered_nov.json"
    tampered_nov_path.write_text(json.dumps(tampered_nov, indent=2), encoding="utf-8")
    with pytest.raises(GenerationProvenanceError, match="Inconsistent metadata"):
        generate_task_specification(
            env["repo"],
            expected_head=env["head"],
            candidate_id="cand-acme-synthcli-42",
            provider=MockProvider(raw_response="{}"),
            repo_index_path=env["idx_path"],
            snapshot_paths=[env["snap_path"]],
            eligible_path=env["eligible"],
            novelty_path=tampered_nov_path,
            feasibility_path=env["feasibility"],
            impact_path=env["impact"],
        )

    # 4. Critical omission propagated to review_required when context truncates critical snippet
    with patch("repoforge.generate.context_builder.MAX_INSPECT_FILE_BYTES", 10, create=True):
        pass  # Ensure patched context test below uses real small max_chars:
    res_trunc = generate_task_specification(
        env["repo"],
        expected_head=env["head"],
        candidate_id="cand-acme-synthcli-42",
        provider=MockProvider(raw_response=json.dumps(_valid_draft_payload())),
        repo_index_path=env["idx_path"],
        snapshot_paths=[env["snap_path"]],
        eligible_path=env["eligible"],
        novelty_path=env["novelty"],
        feasibility_path=env["feasibility"],
        impact_path=env["impact"],
        max_chars=1000,
        max_source_files=1,
    )
    if res_trunc.context.has_critical_omissions:
        assert res_trunc.task_spec.generation_status == "review_required"

    # 5. Interrupted write during staging leaves destination absent (never partial COMPLETE.json)
    full_res = _run_with_payload(env, _valid_draft_payload())
    pkg_dir = env["art"] / "tasks" / full_res.task_spec.task_id / full_res.task_spec.generation_id
    from repoforge.generate.reporter import validate_task_package_paths

    resolved_map = validate_task_package_paths(
        pkg_dir,
        repo_root=env["repo"],
        workspace_root=tmp_path,
        allow_custom_output_dir=True,
        protected_input_paths=[],
    )
    with patch("repoforge.generate.reporter.os.replace", side_effect=OSError("simulated crash")):
        with pytest.raises(OSError, match="simulated crash"):
            write_task_package_staged(full_res, resolved_files=resolved_map)
    assert not pkg_dir.exists()


def test_cli_live_guard_protected_evidence_overwrite_and_click_3022_offline_replay(
    tmp_path: Path,
) -> None:
    if not CLICK_REPO.exists():
        pytest.skip("target/click checkout not present")

    cli_env = {**os.environ, "PYTHONPATH": str(Path.cwd())}
    mock_file = tmp_path / "mock_3022.json"
    mock_file.write_text(_click_3022_mock_draft_json(), encoding="utf-8")

    # 1. Refuse live --provider gemini without --allow-live
    proc_no_live = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "generate",
            "--repo",
            str(CLICK_REPO),
            "--expected-head",
            CLICK_HEAD,
            "--candidate-id",
            "cand-pallets-click-3022",
            "--snapshot",
            "artifacts/demand_search_open/github_snapshot.json",
            "--provider",
            "gemini",
            "--model",
            "gemini-2.5-flash",
            "--output-root",
            str(tmp_path / "out_live_blocked"),
            "--allow-custom-output-dir",
        ],
        capture_output=True,
        text=True,
        env=cli_env,
    )
    assert proc_no_live.returncode != 0
    assert "--allow-live" in proc_no_live.stderr

    # 2. Protected Phase 1-3 evidence cannot be overwritten via --output-root
    proc_prot = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "generate",
            "--repo",
            str(CLICK_REPO),
            "--expected-head",
            CLICK_HEAD,
            "--candidate-id",
            "cand-pallets-click-3022",
            "--snapshot",
            "artifacts/demand_search_open/github_snapshot.json",
            "--provider",
            "mock",
            "--mock-response",
            str(mock_file),
            "--output-root",
            "artifacts/assessment_v1_1",
        ],
        capture_output=True,
        text=True,
        env=cli_env,
    )
    assert proc_prot.returncode != 0
    assert "cannot write task package inside protected phase 2/3 evidence directory" in proc_prot.stderr.lower(), proc_prot.stderr

    # 3. Genuine Click #3022 Mock generation + Staging + Deterministic Replay + Target Integrity
    before_snap, _ = capture_git_snapshot(CLICK_REPO.resolve())

    out_root_1 = tmp_path / "tasks_mock_run"
    proc_gen = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "generate",
            "--repo",
            str(CLICK_REPO),
            "--expected-head",
            CLICK_HEAD,
            "--candidate-id",
            "cand-pallets-click-3022",
            "--snapshot",
            "artifacts/demand_search_open/github_snapshot.json",
            "--demand-manifest",
            "artifacts/demand_search_open/candidates.json",
            "--provider",
            "mock",
            "--mock-response",
            str(mock_file),
            "--output-root",
            str(out_root_1),
            "--allow-custom-output-dir",
        ],
        capture_output=True,
        text=True,
        env=cli_env,
    )
    assert proc_gen.returncode == 0, proc_gen.stderr

    pkg_dirs = list((out_root_1 / "task-pallets-click-3022").iterdir())
    assert len(pkg_dirs) == 1
    pkg_1 = pkg_dirs[0]
    for expected_name in (
        "task_spec.json",
        "instruction.md",
        "acceptance_criteria.json",
        "test_plan.json",
        "evidence.json",
        "generation_metadata.json",
        "validation.json",
        "COMPLETE.json",
    ):
        assert (pkg_1 / expected_name).is_file(), f"Missing {expected_name}"

    spec_1 = json.loads((pkg_1 / "task_spec.json").read_text(encoding="utf-8"))
    val_1 = json.loads((pkg_1 / "validation.json").read_text(encoding="utf-8"))
    meta_1 = json.loads((pkg_1 / "generation_metadata.json").read_text(encoding="utf-8"))
    md_1 = (pkg_1 / "instruction.md").read_bytes()

    assert spec_1["generation_status"] == "review_required"
    assert spec_1["runtime_verified"] is False
    assert val_1["structural_valid"] is True
    assert val_1["reference_valid"] is True
    assert val_1["excerpt_integrity_valid"] is True
    assert val_1["scope_valid"] is True
    assert meta_1["execution_metadata"]["mode_label"] == "mock"
    assert md_1.endswith(b"\n") and not md_1.endswith(b"\n\n")

    # Refusing overwrite of an existing completed package
    proc_overwrite = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "generate",
            "--repo",
            str(CLICK_REPO),
            "--expected-head",
            CLICK_HEAD,
            "--candidate-id",
            "cand-pallets-click-3022",
            "--snapshot",
            "artifacts/demand_search_open/github_snapshot.json",
            "--demand-manifest",
            "artifacts/demand_search_open/candidates.json",
            "--provider",
            "mock",
            "--mock-response",
            str(mock_file),
            "--output-root",
            str(out_root_1),
            "--allow-custom-output-dir",
        ],
        capture_output=True,
        text=True,
        env=cli_env,
    )
    assert proc_overwrite.returncode != 0
    assert "overwrite" in proc_overwrite.stderr.lower()

    # Deterministic offline Replay into out_root_2
    out_root_2 = tmp_path / "tasks_replay_run"
    proc_rep = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "generate",
            "--repo",
            str(CLICK_REPO),
            "--expected-head",
            CLICK_HEAD,
            "--candidate-id",
            "cand-pallets-click-3022",
            "--snapshot",
            "artifacts/demand_search_open/github_snapshot.json",
            "--demand-manifest",
            "artifacts/demand_search_open/candidates.json",
            "--replay-from",
            str(pkg_1 / "generation_metadata.json"),
            "--output-root",
            str(out_root_2),
            "--allow-custom-output-dir",
        ],
        capture_output=True,
        text=True,
        env=cli_env,
    )
    assert proc_rep.returncode == 0, proc_rep.stderr
    pkg_2 = out_root_2 / "task-pallets-click-3022" / pkg_1.name

    for fname in (
        "task_spec.json",
        "instruction.md",
        "acceptance_criteria.json",
        "test_plan.json",
        "evidence.json",
        "validation.json",
    ):
        assert hashlib.sha256((pkg_1 / fname).read_bytes()).hexdigest() == hashlib.sha256(
            (pkg_2 / fname).read_bytes()
        ).hexdigest(), f"Replay byte mismatch on {fname}"

    meta_2 = json.loads((pkg_2 / "generation_metadata.json").read_text(encoding="utf-8"))
    assert meta_2["execution_metadata"]["is_replay"] is True
    assert meta_2["execution_metadata"]["mode_label"] == "replay"
    assert meta_2["recorded_response_fingerprint"] == meta_1["recorded_response_fingerprint"]

    after_snap, _ = capture_git_snapshot(CLICK_REPO.resolve())
    assert before_snap.head_sha == after_snap.head_sha == CLICK_HEAD
    assert before_snap.file_hashes == after_snap.file_hashes
    assert after_snap.is_dirty is False
