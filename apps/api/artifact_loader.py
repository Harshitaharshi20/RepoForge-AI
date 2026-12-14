"""Read-only artifact aggregation and live target integrity helpers for the RepoForge API."""

from __future__ import annotations

import io
import json
import os
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from repoforge.factory.providers import check_provider_readiness
from repoforge.intel.git_inspector import capture_git_snapshot

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
TARGET_CLICK_DIR = WORKSPACE_ROOT / "target" / "click"
ARTIFACTS_DIR = WORKSPACE_ROOT / "artifacts"
REPO_INDEX_PATH = ARTIFACTS_DIR / "repo_index.json"
PINNED_CLICK_HEAD = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

# Verified canonical artifact mapping (reads directly from existing JSON files on disk)
VERIFIED_BENCHMARK_SOURCES: list[dict[str, Any]] = [
    {
        "issue_number": 3022,
        "task_id": "task-pallets-click-3022",
        "title": "Add NO_COLOR and FORCE_COLOR environment variable support",
        "verification_path": ARTIFACTS_DIR / "verification" / "task-pallets-click-3022" / "64d3883e26d4-final" / "verification.json",
        "spec_dir": ARTIFACTS_DIR / "tasks_replay_v1_2_reval" / "task-pallets-click-3022" / "6f5003194b94",
        "fallback_spec_dir": ARTIFACTS_DIR / "tasks_live_v1_2" / "task-pallets-click-3022" / "6f5003194b94",
        "test_manifest_path": ARTIFACTS_DIR / "harbor" / "task-pallets-click-3022" / "64d3883e26d4" / "evidence" / "test_manifest.json",
        "harbor_dir": ARTIFACTS_DIR / "harbor" / "task-pallets-click-3022" / "64d3883e26d4",
        "docker_report_path": ARTIFACTS_DIR / "direct-docker-runs" / "click-3022-64d3883e26d4-lf" / "report.json",
        "docker_nop_eval": ARTIFACTS_DIR / "direct-docker-runs" / "click-3022-64d3883e26d4-lf" / "nop" / "evaluation.json",
        "docker_oracle_eval": ARTIFACTS_DIR / "direct-docker-runs" / "click-3022-64d3883e26d4-lf" / "oracle" / "evaluation.json",
        "generation_mode": "offline_fixture",
        "live_spec_reference": "6f5003194b94",
    },
    {
        "issue_number": 2683,
        "task_id": "task-pallets-click-2683",
        "title": "Pass command context when formatting option/command help paths",
        "verification_path": ARTIFACTS_DIR / "factory" / "verification" / "2683" / "verification.json",
        "spec_dir": ARTIFACTS_DIR / "factory" / "specifications" / "task-pallets-click-2683" / "06a49f7785b3",
        "test_manifest_path": ARTIFACTS_DIR / "factory" / "tests" / "2683" / "test_manifest.json",
        "harbor_dir": ARTIFACTS_DIR / "factory" / "harbor" / "task-pallets-click-2683" / "06a49f7785b3",
        "docker_report_path": ARTIFACTS_DIR / "direct-docker-runs" / "click-2683-6efd2a02fe0c" / "report.json",
        "docker_nop_eval": ARTIFACTS_DIR / "direct-docker-runs" / "click-2683-6efd2a02fe0c" / "nop" / "evaluation.json",
        "docker_oracle_eval": ARTIFACTS_DIR / "direct-docker-runs" / "click-2683-6efd2a02fe0c" / "oracle" / "evaluation.json",
        "generation_mode": "offline_fixture",
    },
    {
        "issue_number": 1428,
        "task_id": "task-pallets-click-1428",
        "title": "Allow click.Path(exists=False) to reject existing paths",
        "verification_path": ARTIFACTS_DIR / "factory" / "verification" / "1428" / "verification.json",
        "spec_dir": ARTIFACTS_DIR / "factory" / "specifications" / "task-pallets-click-1428" / "61f7def3fbba",
        "test_manifest_path": ARTIFACTS_DIR / "factory" / "tests" / "1428" / "test_manifest.json",
        "harbor_dir": ARTIFACTS_DIR / "factory" / "harbor" / "task-pallets-click-1428" / "61f7def3fbba",
        "docker_report_path": ARTIFACTS_DIR / "direct-docker-runs" / "click-1428-3b59494ba4ff" / "report.json",
        "docker_nop_eval": ARTIFACTS_DIR / "direct-docker-runs" / "click-1428-3b59494ba4ff" / "nop" / "evaluation.json",
        "docker_oracle_eval": ARTIFACTS_DIR / "direct-docker-runs" / "click-1428-3b59494ba4ff" / "oracle" / "evaluation.json",
        "generation_mode": "offline_fixture",
    },
    {
        "issue_number": 3788,
        "task_id": "task-pallets-click-3788",
        "title": "Support hidden=True on click.Argument",
        "verification_path": ARTIFACTS_DIR / "factory" / "verification" / "3788" / "verification.json",
        "spec_dir": ARTIFACTS_DIR / "factory" / "specifications" / "task-pallets-click-3788" / "132c7a8411a2",
        "test_manifest_path": ARTIFACTS_DIR / "factory" / "tests" / "3788" / "test_manifest.json",
        "harbor_dir": ARTIFACTS_DIR / "factory" / "harbor" / "task-pallets-click-3788" / "132c7a8411a2",
        "docker_report_path": ARTIFACTS_DIR / "direct-docker-runs" / "click-3788-6ead3e219535" / "report.json",
        "docker_nop_eval": ARTIFACTS_DIR / "direct-docker-runs" / "click-3788-6ead3e219535" / "nop" / "evaluation.json",
        "docker_oracle_eval": ARTIFACTS_DIR / "direct-docker-runs" / "click-3788-6ead3e219535" / "oracle" / "evaluation.json",
        "generation_mode": "offline_fixture",
    },
    {
        "issue_number": 2679,
        "task_id": "task-pallets-click-2679",
        "title": "Allow hiding numeric range descriptions via Option(show_range=False)",
        "verification_path": ARTIFACTS_DIR / "factory" / "verification" / "2679" / "verification.json",
        "spec_dir": ARTIFACTS_DIR / "factory" / "specifications" / "task-pallets-click-2679" / "5bbaaeb44a6c",
        "test_manifest_path": ARTIFACTS_DIR / "factory" / "tests" / "2679" / "test_manifest.json",
        "harbor_dir": ARTIFACTS_DIR / "factory" / "harbor" / "task-pallets-click-2679" / "5bbaaeb44a6c",
        "docker_report_path": ARTIFACTS_DIR / "direct-docker-runs" / "factory-2679-crlf-fixed" / "report.json",
        "docker_nop_eval": ARTIFACTS_DIR / "direct-docker-runs" / "factory-2679-crlf-fixed" / "nop" / "evaluation.json",
        "docker_oracle_eval": ARTIFACTS_DIR / "direct-docker-runs" / "factory-2679-crlf-fixed" / "oracle" / "evaluation.json",
        "generation_mode": "offline_fixture",
        "live_spec_reference": "b09d3beac6de",
    },
]


def _read_json(path: Path) -> dict[str, Any] | list[Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _rel_ws(path: Path) -> str:
    try:
        return path.resolve().relative_to(WORKSPACE_ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _first_existing(paths: list[Path]) -> Path | None:
    for p in paths:
        if p.exists():
            return p
    return None


def get_provider_readiness_summary() -> dict[str, Any]:
    """Evaluate mock, replay, and live Gemini readiness without ever exposing credentials."""
    env = os.environ
    mock_r = check_provider_readiness(
        provider_id="mock",
        model_id="mock-factory-v1",
        execution_mode="offline_fixture",
        allow_live=False,
        env=env,
    )
    replay_r = check_provider_readiness(
        provider_id="replay",
        model_id="replay-v1",
        execution_mode="replay",
        allow_live=False,
        env=env,
    )
    gemini_r = check_provider_readiness(
        provider_id="gemini",
        model_id="gemini-3.5-flash-lite",
        execution_mode="live",
        allow_live=True,
        env=env,
    )
    return {
        "server_gemini_key_configured": gemini_r.credential_present,
        "server_github_token_configured": bool(env.get("GITHUB_TOKEN", "").strip()),
        "providers": [
            mock_r.model_dump(mode="json"),
            replay_r.model_dump(mode="json"),
            gemini_r.model_dump(mode="json"),
        ],
    }


def get_repository_integrity() -> dict[str, Any]:
    """Run live read-only Git snapshot integrity verification on target/click against repo_index.json."""
    index_data = _read_json(REPO_INDEX_PATH) or {}
    integrity_blk = index_data.get("integrity") or {}
    before_blk = integrity_blk.get("before") or {}
    expected_head = integrity_blk.get("expected_head") or before_blk.get("head_sha") or PINNED_CLICK_HEAD
    if not TARGET_CLICK_DIR.is_dir():
        return {
            "repo_path": "target/click",
            "present": False,
            "integrity_verified": False,
            "error": "target/click directory not found",
        }
    snap, modes = capture_git_snapshot(TARGET_CLICK_DIR)
    indexed_files: dict[str, str] = before_blk.get("file_hashes") or {}
    hash_mismatches = [
        path
        for path, digest in snap.file_hashes.items()
        if indexed_files.get(path) != digest
    ]
    integrity_ok = (
        snap.head_sha == expected_head
        and not snap.is_dirty
        and len(snap.file_hashes) == len(indexed_files)
        and not hash_mismatches
    )
    return {
        "repo_path": "target/click",
        "repository": f"pallets/{index_data.get('repo_name', 'click')}",
        "present": True,
        "expected_head": expected_head,
        "actual_head": snap.head_sha,
        "head_matched": snap.head_sha == expected_head,
        "is_dirty": snap.is_dirty,
        "status_lines": snap.status_lines,
        "tracked_file_count": snap.tracked_file_count,
        "indexed_file_count": len(indexed_files),
        "hash_mismatches": hash_mismatches,
        "symlink_count": len(snap.tracked_symlinks),
        "mode_120000_count": sum(1 for m in modes.values() if m == "120000"),
        "integrity_verified": integrity_ok,
        "protected_targets": [
            "target/",
            "reports/baseline.txt",
            ".gitignore",
            "AGENTS.md",
            "pyproject.toml",
            "repoforge/",
            "tests/",
            ".git/",
            ".venv/",
            "docs/",
            "CHANGELOG.md",
        ],
        "safety_note": (
            "Application-level path, symlink/junction, and Git integrity guards protect target/click; "
            "direct host container verification provides process/filesystem isolation only inside container runs."
        ),
    }


def get_repo_intel() -> dict[str, Any]:
    """Return full Repository Intelligence v1 index metrics, modules, tests, and heuristic mappings."""
    index_data = _read_json(REPO_INDEX_PATH)
    if not isinstance(index_data, dict):
        return {"available": False, "error": "artifacts/repo_index.json not found"}
    integrity_blk = index_data.get("integrity") or {}
    before_blk = integrity_blk.get("before") or {}
    indexed_hashes: dict[str, str] = before_blk.get("file_hashes") or {}
    summary_blk = index_data.get("summary") or {}
    modules = index_data.get("modules", [])
    tests = index_data.get("tests", [])
    mappings = index_data.get("test_mappings", [])
    imports = index_data.get("import_graph", [])
    total_symbols = summary_blk.get("total_symbols") or sum(len(m.get("symbols", [])) for m in modules)

    ext_counts: dict[str, int] = {}
    for rel_path in indexed_hashes:
        ext = Path(rel_path).suffix or "(no ext)"
        ext_counts[ext] = ext_counts.get(ext, 0) + 1

    mapping_methods: dict[str, int] = {}
    for mp in mappings:
        m = mp.get("mapping_method", "unknown")
        mapping_methods[m] = mapping_methods.get(m, 0) + 1

    cfg = index_data.get("config", {})
    return {
        "available": True,
        "schema_version": index_data.get("schema_version"),
        "analyzer_version": index_data.get("engine"),
        "repository": f"pallets/{index_data.get('repo_name', 'click')}",
        "git_head": integrity_blk.get("expected_head") or before_blk.get("head_sha"),
        "coverage_disclaimer": index_data.get("coverage_disclaimer"),
        "stats": summary_blk,
        "summary": {
            "tracked_files": before_blk.get("tracked_file_count") or len(indexed_hashes),
            "source_modules": summary_blk.get("total_source_files", len(modules)),
            "source_lines": summary_blk.get("total_source_lines"),
            "indexed_symbols": total_symbols,
            "internal_imports": summary_blk.get("total_internal_import_edges", len(imports)),
            "test_files": summary_blk.get("total_test_files", len(tests)),
            "pytest_files": summary_blk.get("total_pytest_files"),
            "typing_files": summary_blk.get("total_typing_files"),
            "test_cases": summary_blk.get("total_test_cases"),
            "heuristic_mappings": summary_blk.get("total_mappings", len(mappings)),
            "unmapped_source_modules": summary_blk.get("unmapped_source_modules", []),
            "parse_errors": summary_blk.get("parse_error_count", len(index_data.get("parse_errors", []))),
            "warnings": len(index_data.get("warnings", [])),
        },
        "config": cfg,
        "dependencies": cfg.get("runtime_dependencies", []),
        "dependency_groups": cfg.get("dependency_groups", {}),
        "extension_breakdown": ext_counts,
        "mapping_method_breakdown": mapping_methods,
        "modules": [
            {
                "module_name": m.get("module_name"),
                "relative_path": m.get("relative_path") or m.get("file_path"),
                "line_count": m.get("line_count") or m.get("loc"),
                "symbol_count": len(m.get("symbols", [])),
                "imports": m.get("imports", []),
                "symbols": [
                    {
                        "name": s.get("name"),
                        "qualname": s.get("qualname"),
                        "kind": s.get("kind"),
                        "lineno": s.get("lineno"),
                        "end_lineno": s.get("end_lineno"),
                    }
                    for s in m.get("symbols", [])
                ],
            }
            for m in modules
        ],
        "tests": tests,
        "test_mappings": mappings,
        "internal_imports": imports,
        "warnings": index_data.get("warnings", []),
        "errors": index_data.get("parse_errors", []),
    }


def _collect_demand_sources() -> dict[str, Any]:
    """Load real Phase 2 and Phase 2.1 demand manifests and snapshots."""
    sources = [
        ("v2_1_issues_all", ARTIFACTS_DIR / "demand_v2_1"),
        ("v2_1_search_open", ARTIFACTS_DIR / "demand_search_open"),
    ]
    records_by_issue: dict[int, dict[str, Any]] = {}
    source_summaries: list[dict[str, Any]] = []
    for source_name, dir_path in sources:
        for manifest_kind, filename, array_key in (
            ("accepted", "candidates.json", "candidates"),
            ("review_required", "review_required.json", "review_required"),
            ("rejected", "rejected.json", "rejected"),
        ):
            payload = _read_json(dir_path / filename)
            if not isinstance(payload, dict):
                continue
            cands = payload.get(array_key, [])
            clf_meta = payload.get("classifier_metadata") or {}
            source_summaries.append(
                {
                    "source": source_name,
                    "manifest_kind": manifest_kind,
                    "path": _rel_ws(dir_path / filename),
                    "count": len(cands),
                    "classifier_version": clf_meta.get("classifier_version") or payload.get("classifier_version"),
                    "snapshot_fingerprint": payload.get("snapshot_fingerprint"),
                }
            )
            for item in cands:
                prov = item.get("provenance") or {}
                cls_block = item.get("classification") or {}
                score_block = item.get("score") or {}
                num = int(prov.get("issue_number") or item.get("issue_number"))
                total_score = float(score_block.get("total_score") or item.get("demand_score") or 0.0)
                entry = {
                    "candidate_id": item.get("candidate_id"),
                    "issue_number": num,
                    "url": prov.get("url") or item.get("url"),
                    "title": prov.get("original_title") or item.get("title"),
                    "state": prov.get("state"),
                    "labels": prov.get("labels", []),
                    "created_at": prov.get("created_at"),
                    "updated_at": prov.get("updated_at"),
                    "category": cls_block.get("category") or item.get("category"),
                    "confidence": cls_block.get("confidence"),
                    "classification_evidence": cls_block.get("evidence", []),
                    "disposition": item.get("disposition", manifest_kind),
                    "disposition_reason": item.get("disposition_reason"),
                    "disposition_evidence": item.get("disposition_evidence", []),
                    "demand_score": total_score,
                    "score_breakdown": score_block,
                    "module_hints": (item.get("repo_provenance") or {}).get("module_hints", []),
                    "is_duplicate": bool(item.get("is_duplicate", False)),
                    "source_feed": source_name,
                    "manifest_kind": manifest_kind,
                }
                prev = records_by_issue.get(num)
                if prev is None or (prev.get("demand_score", 0.0) < entry["demand_score"]):
                    records_by_issue[num] = entry

    items = sorted(records_by_issue.values(), key=lambda r: (-float(r.get("demand_score", 0)), r["issue_number"]))
    dispositions: dict[str, int] = {}
    categories: dict[str, int] = {}
    for r in items:
        d = r.get("disposition", r.get("manifest_kind", "unknown"))
        c = r.get("category", "unknown")
        dispositions[d] = dispositions.get(d, 0) + 1
        categories[c] = categories.get(c, 0) + 1

    return {
        "source_summaries": source_summaries,
        "total_unique_issues": len(items),
        "disposition_counts": dispositions,
        "category_counts": categories,
        "candidates": items,
    }


def get_demand_explorer() -> dict[str, Any]:
    return _collect_demand_sources()


def get_assessment_summary() -> dict[str, Any]:
    """Load real Phase 3 assessment manifests (v1.1.0 hardened and historical v1.0.0) without merging hidden promotions."""
    v11_dir = ARTIFACTS_DIR / "assessment_v1_1"
    v10_dir = ARTIFACTS_DIR / "assessment"

    def _read_assess_dir(base: Path) -> dict[str, Any]:
        elig = _read_json(base / "eligible_candidates.json") or {}
        rev = _read_json(base / "review_required.json") or {}
        excl = _read_json(base / "excluded_candidates.json") or {}
        nov = _read_json(base / "novelty_assessments.json") or {}
        feas = _read_json(base / "feasibility_assessments.json") or {}
        imp = _read_json(base / "impact_analysis.json") or {}

        nov_by_id = {n["candidate_id"]: n for n in nov.get("assessments", [])}
        feas_by_id = {f["candidate_id"]: f for f in feas.get("assessments", [])}
        imp_by_id = {i["candidate_id"]: i for i in imp.get("impacts", [])}

        combined: list[dict[str, Any]] = []
        for grp, dlist in (
            ("eligible", elig.get("decisions", [])),
            ("review_required", rev.get("decisions", [])),
            ("excluded", excl.get("decisions", [])),
        ):
            for dec in dlist:
                cid = dec["candidate_id"]
                combined.append(
                    {
                        **dec,
                        "bucket": grp,
                        "novelty_detail": nov_by_id.get(cid),
                        "feasibility_detail": feas_by_id.get(cid),
                        "impact_detail": imp_by_id.get(cid),
                    }
                )
        combined.sort(key=lambda d: d["issue_number"])
        return {
            "path": _rel_ws(base),
            "counts": {
                "eligible": len(elig.get("decisions", [])),
                "review_required": len(rev.get("decisions", [])),
                "excluded": len(excl.get("decisions", [])),
                "total": len(combined),
            },
            "decisions": combined,
        }

    return {
        "hardened_v1_1": _read_assess_dir(v11_dir),
        "baseline_v1_0": _read_assess_dir(v10_dir),
    }


def _extract_benchmark_record(cfg: dict[str, Any]) -> dict[str, Any]:
    ver = _read_json(cfg["verification_path"]) or {}
    nop = ver.get("nop", {})
    oracle = ver.get("oracle", {})
    reg = ver.get("regression", {})
    muts_raw = ver.get("mutations", {})
    docker_rep = _read_json(cfg["docker_report_path"]) or {}
    docker_nop = _read_json(cfg["docker_nop_eval"]) or {}
    docker_ora = _read_json(cfg["docker_oracle_eval"]) or {}
    test_man = _read_json(cfg["test_manifest_path"]) or {}

    spec_dir = cfg["spec_dir"]
    if not (spec_dir / "task_spec.json").is_file() and "fallback_spec_dir" in cfg:
        spec_dir = cfg["fallback_spec_dir"]
    spec = _read_json(spec_dir / "task_spec.json") or {}
    val = _read_json(spec_dir / "validation.json") or {}

    mut_items: list[dict[str, Any]] = []
    if isinstance(muts_raw, dict):
        for mut_id, mdata in muts_raw.items():
            if not isinstance(mdata, dict):
                continue
            mres = mdata.get("result", {})
            mut_items.append(
                {
                    "mutation_id": mut_id,
                    "expected_test": mdata.get("expected_test"),
                    "killed": bool(mdata.get("killed")),
                    "mutation_patch_sha256": mdata.get("mutation_patch_sha256"),
                    "counts": mres.get("counts", {}),
                    "pytest_summary": mres.get("pytest_summary"),
                }
            )

    harbor_dir: Path = cfg["harbor_dir"]
    harbor_sha_file = harbor_dir.parent / f"{harbor_dir.name}.sha256"
    if not harbor_sha_file.is_file():
        harbor_sha_file = harbor_dir / "PACKAGE_SHA256.txt"
    oracle_counts = oracle.get("counts", {})
    nop_counts = nop.get("counts", {})
    reg_base_counts = reg.get("baseline", {}).get("counts", {})
    reg_ref_counts = reg.get("reference", {}).get("counts", {})

    gates = ver.get("gates", {})
    return {
        "issue_number": cfg["issue_number"],
        "task_id": cfg["task_id"],
        "title": spec.get("task_title") or cfg["title"],
        "generation_id": ver.get("generation_id"),
        "generation_mode": cfg["generation_mode"],
        "live_spec_reference": cfg.get("live_spec_reference"),
        "baseline_head_sha": ver.get("baseline_head_sha"),
        "local_runtime_verified": bool(ver.get("runtime_verified")),
        "direct_docker_verified": docker_rep.get("disposition") == "DIRECT_DOCKER_VERIFIED",
        "harbor_runtime_verified": bool(docker_rep.get("harbor_runtime_verified", False)),
        "gates": gates,
        "nop": {
            "status": nop.get("status"),
            "exit_code": nop.get("exit_code"),
            "counts": nop_counts,
            "summary": nop.get("pytest_summary"),
            "cases": nop.get("cases", []),
        },
        "oracle": {
            "status": oracle.get("status"),
            "exit_code": oracle.get("exit_code"),
            "counts": oracle_counts,
            "summary": oracle.get("pytest_summary"),
            "cases": oracle.get("cases", []),
        },
        "regression": {
            "baseline_summary": reg.get("baseline", {}).get("pytest_summary"),
            "baseline_counts": reg_base_counts,
            "reference_summary": reg.get("reference", {}).get("pytest_summary"),
            "reference_counts": reg_ref_counts,
            "new_failures": reg.get("new_failures", []),
        },
        "mutations": mut_items,
        "mutants_total": len(mut_items),
        "mutants_killed": sum(1 for m in mut_items if m["killed"]),
        "implementation_constraints": ver.get("implementation_constraints", {}),
        "integrity": {
            "head_unchanged": not (ver.get("integrity", {}).get("diff", {}).get("head_changed", False)),
            "status_unchanged": not (ver.get("integrity", {}).get("diff", {}).get("status_changed", False)),
            "tracked_file_count": len(ver.get("integrity", {}).get("before", {}).get("file_hashes", {})),
        },
        "docker": {
            "disposition": docker_rep.get("disposition"),
            "harbor_runtime_verified": bool(docker_rep.get("harbor_runtime_verified", False)),
            "image_tag": (docker_rep.get("image", {}).get("RepoTags") or [None])[0],
            "nop_verdict": docker_nop.get("verdict"),
            "nop_summary": docker_nop.get("pytest_summary"),
            "oracle_verdict": docker_ora.get("verdict"),
            "oracle_summary": docker_ora.get("pytest_summary"),
            "oracle_crlf_normalized_files": docker_rep.get("oracle_crlf_normalized_files", {}),
            "report_path": _rel_ws(cfg["docker_report_path"]),
        },
        "artifacts": {
            "verification_path": _rel_ws(cfg["verification_path"]),
            "specification_dir": _rel_ws(spec_dir),
            "test_manifest_path": _rel_ws(cfg["test_manifest_path"]),
            "harbor_dir": _rel_ws(harbor_dir),
            "harbor_exists": harbor_dir.is_dir(),
            "reference_patch_sha256": ver.get("reference_patch_sha256"),
            "test_patch_sha256": ver.get("independent_test_patch_sha256"),
        },
        "test_function_count": test_man.get("test_function_count"),
        "specification_summary": {
            "requirements_count": len(spec.get("functional_requirements", [])),
            "acceptance_criteria_count": len(spec.get("acceptance_criteria", [])),
            "test_scenarios_count": len(spec.get("test_scenarios", [])),
            "validation_disposition": val.get("final_disposition"),
        },
    }


def get_verified_benchmarks() -> list[dict[str, Any]]:
    return [_extract_benchmark_record(cfg) for cfg in VERIFIED_BENCHMARK_SOURCES]


def get_benchmark_detail(issue_number: int) -> dict[str, Any] | None:
    for cfg in VERIFIED_BENCHMARK_SOURCES:
        if cfg["issue_number"] == issue_number:
            record = _extract_benchmark_record(cfg)
            spec_dir = cfg["spec_dir"]
            if not (spec_dir / "task_spec.json").is_file() and "fallback_spec_dir" in cfg:
                spec_dir = cfg["fallback_spec_dir"]
            record["specification"] = _read_json(spec_dir / "task_spec.json")
            record["validation"] = _read_json(spec_dir / "validation.json")
            instruction = spec_dir / "instruction.md"
            record["instruction_md"] = instruction.read_text(encoding="utf-8") if instruction.is_file() else None
            return record
    return None


def build_benchmark_zip_bytes(issue_number: int) -> tuple[bytes, str] | None:
    """Safely zip an approved Harbor benchmark package directory in memory."""
    for cfg in VERIFIED_BENCHMARK_SOURCES:
        if cfg["issue_number"] == issue_number:
            harbor_dir: Path = cfg["harbor_dir"].resolve()
            if not harbor_dir.is_dir() or not harbor_dir.is_relative_to(ARTIFACTS_DIR.resolve()):
                return None
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for p in sorted(harbor_dir.rglob("*")):
                    if p.is_file() and not p.is_symlink():
                        rel = p.relative_to(harbor_dir.parent).as_posix()
                        zf.write(p, arcname=rel)
            filename = f"{cfg['task_id']}-{harbor_dir.name}.zip"
            return buf.getvalue(), filename
    return None


def get_rejected_challenges() -> dict[str, Any]:
    """Load real rejected/failed benchmark challenges (#2992 regression failure, #3077 doc-only, historical gates)."""
    v2992 = _read_json(ARTIFACTS_DIR / "factory" / "verification" / "2992" / "verification.json") or {}
    v2992_r2 = _read_json(ARTIFACTS_DIR / "factory" / "verification" / "2992-r2" / "verification.json") or {}
    spec_2992 = _read_json(ARTIFACTS_DIR / "factory" / "specifications" / "task-pallets-click-2992" / "ee323ebc4c82" / "task_spec.json") or {}

    excl_v11 = _read_json(ARTIFACTS_DIR / "assessment_v1_1" / "excluded_candidates.json") or {}
    excl_3077 = next(
        (d for d in excl_v11.get("decisions", []) if d.get("issue_number") == 3077),
        {},
    )
    rej_demand = _read_json(ARTIFACTS_DIR / "demand_v2_1" / "rejected.json") or {}
    dem_3077 = next(
        (c for c in rej_demand.get("rejected", []) if (c.get("provenance") or {}).get("issue_number") == 3077),
        {},
    )
    dem_3077_prov = dem_3077.get("provenance") or {}
    dem_3077_cls = dem_3077.get("classification") or {}
    hist_82aa = _read_json(ARTIFACTS_DIR / "tasks_live" / "task-pallets-click-3022" / "82aa1a63f95d" / "validation.json") or {}

    reg_2992_base = v2992.get("regression", {}).get("baseline", {})
    reg_2992_ref = v2992.get("regression", {}).get("reference", {})
    reg_2992_failures = [
        c for c in reg_2992_ref.get("cases", []) if c.get("outcome") not in {"passed", "skipped", "xfailed"}
    ]

    return {
        "runtime_regression_rejections": [
            {
                "issue_number": 2992,
                "task_id": "task-pallets-click-2992",
                "title": spec_2992.get("task_title") or "Include usage information in introspection",
                "rejection_stage": "Stage 8 Runtime Regression Gate",
                "gates": v2992.get("gates", {}),
                "nop_summary": v2992.get("nop", {}).get("pytest_summary"),
                "oracle_summary": v2992.get("oracle", {}).get("pytest_summary"),
                "regression_baseline_summary": reg_2992_base.get("pytest_summary"),
                "regression_reference_summary": reg_2992_ref.get("pytest_summary"),
                "new_failures": v2992.get("regression", {}).get("new_failures", []),
                "failing_cases": reg_2992_failures,
                "root_cause": (
                    "Expanding Command.to_info_dict() breaks Click introspection dictionary contracts; "
                    "4 existing pytest cases in tests/test_info_dict.py failed against the reference patch."
                ),
                "evidence_paths": [
                    "artifacts/factory/verification/2992/verification.json",
                    "artifacts/factory/verification/2992-r2/verification.json",
                ],
                "retry_verified_same_failure": bool(v2992_r2) and not v2992_r2.get("runtime_verified", True),
            }
        ],
        "demand_and_assessment_exclusions": [
            {
                "issue_number": 3077,
                "candidate_id": excl_3077.get("candidate_id") or dem_3077.get("candidate_id") or "cand-pallets-click-3077",
                "title": excl_3077.get("original_title") or dem_3077_prov.get("original_title") or "Documentation issue #3077",
                "url": excl_3077.get("url") or dem_3077_prov.get("url"),
                "category": dem_3077_cls.get("category") or excl_3077.get("feature_scope") or "documentation",
                "demand_disposition": dem_3077.get("disposition"),
                "assessment_outcome": excl_3077.get("outcome", "excluded"),
                "reasons": excl_3077.get("decision_reasons") or dem_3077.get("disposition_evidence") or [],
                "evidence_paths": [
                    "artifacts/demand_v2_1/rejected.json",
                    "artifacts/assessment_v1_1/excluded_candidates.json",
                ],
            },
            *[
                {
                    "issue_number": d.get("issue_number"),
                    "candidate_id": d.get("candidate_id"),
                    "title": d.get("original_title"),
                    "url": d.get("url"),
                    "category": d.get("feature_scope"),
                    "assessment_outcome": d.get("outcome"),
                    "reasons": d.get("decision_reasons", []),
                    "evidence_paths": ["artifacts/assessment_v1_1/excluded_candidates.json"],
                }
                for d in excl_v11.get("decisions", [])
                if d.get("issue_number") != 3077
            ],
        ],
        "historical_gate_rejections": [
            {
                "task_id": hist_82aa.get("task_id", "task-pallets-click-3022"),
                "generation_id": hist_82aa.get("generation_id", "82aa1a63f95d"),
                "disposition": hist_82aa.get("final_disposition", "rejected"),
                "reasons": hist_82aa.get("disposition_reasons", []),
                "errors": hist_82aa.get("errors", []),
                "evidence_path": "artifacts/tasks_live/task-pallets-click-3022/82aa1a63f95d/validation.json",
            }
        ],
    }


def get_live_ai_evidence() -> dict[str, Any]:
    """Load real live Gemini generation and preserved HTTP 503 repair failure evidence."""
    live_3022_meta = _read_json(ARTIFACTS_DIR / "tasks_live_v1_2" / "task-pallets-click-3022" / "6f5003194b94" / "generation_metadata.json") or {}
    live_3022_val = _read_json(ARTIFACTS_DIR / "tasks_live_v1_2" / "task-pallets-click-3022" / "6f5003194b94" / "validation.json") or {}

    live_2679_meta = _read_json(ARTIFACTS_DIR / "factory_live_2679" / "specifications" / "task-pallets-click-2679" / "b09d3beac6de" / "generation_metadata.json") or {}
    live_2679_val = _read_json(ARTIFACTS_DIR / "factory_live_2679" / "specifications" / "task-pallets-click-2679" / "b09d3beac6de" / "validation.json") or {}

    repair_503 = _read_json(ARTIFACTS_DIR / "factory_live_2679" / "specifications" / "_failed_diagnostics" / "task-pallets-click-2679" / "cb413a960291.failure.json") or {}
    repair_preflight = _read_json(ARTIFACTS_DIR / "factory_live_2679" / "repair_request_preflight.json") or {}

    return {
        "live_generations": [
            {
                "issue_number": 3022,
                "generation_id": live_3022_meta.get("generation_id", "6f5003194b94"),
                "provider_id": live_3022_meta.get("provider_id"),
                "model_id": live_3022_meta.get("model_id"),
                "mode": (live_3022_meta.get("execution_metadata") or {}).get("mode_label"),
                "finish_reason": (live_3022_meta.get("execution_metadata") or {}).get("finish_reason"),
                "token_usage": (live_3022_meta.get("execution_metadata") or {}).get("token_usage", {}),
                "latency_ms": (live_3022_meta.get("execution_metadata") or {}).get("latency_ms"),
                "response_fingerprint": live_3022_meta.get("recorded_response_fingerprint"),
                "disposition": live_3022_val.get("final_disposition"),
                "package_path": "artifacts/tasks_live_v1_2/task-pallets-click-3022/6f5003194b94",
            },
            {
                "issue_number": 2679,
                "generation_id": live_2679_meta.get("generation_id", "b09d3beac6de"),
                "provider_id": live_2679_meta.get("provider_id"),
                "model_id": live_2679_meta.get("model_id"),
                "mode": (live_2679_meta.get("execution_metadata") or {}).get("mode_label"),
                "finish_reason": (live_2679_meta.get("execution_metadata") or {}).get("finish_reason"),
                "token_usage": (live_2679_meta.get("execution_metadata") or {}).get("token_usage", {}),
                "latency_ms": (live_2679_meta.get("execution_metadata") or {}).get("latency_ms"),
                "response_fingerprint": live_2679_meta.get("recorded_response_fingerprint"),
                "disposition": live_2679_val.get("final_disposition"),
                "blocking_reasons": live_2679_val.get("blocking_reasons", []),
                "package_path": "artifacts/factory_live_2679/specifications/task-pallets-click-2679/b09d3beac6de",
            },
        ],
        "live_repair_failure": {
            "issue_number": 2679,
            "revision_id": "cb413a960291",
            "provider_id": repair_503.get("provider_id"),
            "model_id": repair_503.get("model_id"),
            "failure_category": repair_503.get("failure_category"),
            "attempts": repair_503.get("attempts"),
            "latency_ms": repair_503.get("latency_ms"),
            "max_output_tokens": repair_503.get("max_output_tokens"),
            "error_message": repair_503.get("error_message"),
            "preflight_prompt_chars": repair_preflight.get("serialized_prompt_chars"),
            "preflight_request_bytes": repair_preflight.get("serialized_request_bytes"),
            "diagnostic_path": "artifacts/factory_live_2679/specifications/_failed_diagnostics/task-pallets-click-2679/cb413a960291.failure.json",
        },
    }


def list_factory_runs() -> list[dict[str, Any]]:
    """Discover all persisted factory runs across workspace artifact roots."""
    candidates: list[Path] = [
        ARTIFACTS_DIR / "factory",
        ARTIFACTS_DIR / "factory_live_2679",
    ]
    runs_root = ARTIFACTS_DIR / "factory_runs"
    if runs_root.is_dir():
        candidates.extend(sorted(p for p in runs_root.iterdir() if p.is_dir()))

    out: list[dict[str, Any]] = []
    for d in candidates:
        run_json = _read_json(d / "factory_run.json")
        state_json = _read_json(d / "factory_state.json")
        sum_json = _read_json(d / "factory_summary.json")
        payload = run_json or state_json
        if not isinstance(payload, dict):
            continue
        out.append(
            {
                "run_id": payload.get("run_id"),
                "dir_name": d.name,
                "output_dir": _rel_ws(d),
                "provider_id": (payload.get("provider_and_mode") or {}).get("provider_id") or payload.get("provider_id"),
                "model_id": (payload.get("provider_and_mode") or {}).get("model_id") or payload.get("model_id"),
                "execution_mode": (payload.get("provider_and_mode") or {}).get("execution_mode") or payload.get("execution_mode"),
                "baseline_commit": payload.get("baseline_commit") or payload.get("baseline_head_sha"),
                "integrity_verified": (payload.get("integrity_status") or {}).get("verified", payload.get("integrity_verified")),
                "counts": (sum_json or {}).get("state_counts") or payload.get("counts") or {},
                "tasks": payload.get("tasks", []),
                "remaining_blockers": payload.get("remaining_blockers", []),
            }
        )
    return out


def get_factory_run_detail(run_key: str) -> dict[str, Any] | None:
    for item in list_factory_runs():
        if item["run_id"] == run_key or item["dir_name"] == run_key:
            d = WORKSPACE_ROOT / item["output_dir"]
            md_path = d / "factory_report.md"
            return {
                **item,
                "factory_report_md": md_path.read_text(encoding="utf-8") if md_path.is_file() else None,
            }
    return None


def get_specification_detail(generation_id: str) -> dict[str, Any] | None:
    """Safely look up an approved or reviewed task specification package by generation_id."""
    if not generation_id.replace("-", "").replace("_", "").isalnum():
        return None
    for spec_path in sorted(ARTIFACTS_DIR.rglob("task_spec.json")):
        pkg_dir = spec_path.parent
        if pkg_dir.name == generation_id or spec_path.parent.name.endswith(generation_id):
            spec = _read_json(spec_path)
            if isinstance(spec, dict) and spec.get("generation_id") == generation_id:
                inst = pkg_dir / "instruction.md"
                return {
                    "package_dir": _rel_ws(pkg_dir),
                    "specification": spec,
                    "validation": _read_json(pkg_dir / "validation.json"),
                    "metadata": _read_json(pkg_dir / "generation_metadata.json"),
                    "acceptance_criteria": _read_json(pkg_dir / "acceptance_criteria.json"),
                    "test_plan": _read_json(pkg_dir / "test_plan.json"),
                    "instruction_md": inst.read_text(encoding="utf-8") if inst.is_file() else None,
                }
    return None


def get_overview_payload() -> dict[str, Any]:
    """Compute real project-wide dashboard overview directly from persisted artifacts and live git integrity."""
    benchmarks = get_verified_benchmarks()
    rejected = get_rejected_challenges()
    intel = get_repo_intel()
    demand = _collect_demand_sources()
    assess = get_assessment_summary()
    integrity = get_repository_integrity()
    live_ai = get_live_ai_evidence()
    runs = list_factory_runs()
    readiness = get_provider_readiness_summary()

    passing_feature_tests = sum(int(b["oracle"]["counts"].get("passed", 0)) for b in benchmarks)
    total_mutants_killed = sum(int(b["mutants_killed"]) for b in benchmarks)
    total_mutants = sum(int(b["mutants_total"]) for b in benchmarks)
    direct_docker_count = sum(1 for b in benchmarks if b["direct_docker_verified"])
    harbor_verified_count = sum(1 for b in benchmarks if b["harbor_runtime_verified"])

    return {
        "project": {
            "name": "RepoForge AI",
            "tagline": "From real developer problems to verified, regression-safe coding challenges.",
            "core_principle": "AI proposes. RepoForge verifies. Developers remain in control.",
            "target_repository": "pallets/click",
            "target_version": "Click 8.5.1",
            "pinned_baseline": PINNED_CLICK_HEAD,
        },
        "metrics": {
            "verified_benchmarks": len(benchmarks),
            "passing_feature_test_cases": passing_feature_tests,
            "mutants_detected": total_mutants_killed,
            "mutants_total": total_mutants,
            "tracked_repository_files": integrity.get("tracked_file_count", 0),
            "unchanged_tracked_files": (
                integrity.get("tracked_file_count", 0) - len(integrity.get("hash_mismatches", []))
                if integrity.get("integrity_verified")
                else 0
            ),
            "direct_docker_verified_count": direct_docker_count,
            "harbor_runtime_verified_count": harbor_verified_count,
            "unique_demand_issues": demand.get("total_unique_issues", 0),
            "hardened_review_required_count": assess["hardened_v1_1"]["counts"]["review_required"],
            "excluded_count": assess["hardened_v1_1"]["counts"]["excluded"],
            "rejected_regression_count": len(rejected["runtime_regression_rejections"]),
        },
        "integrity": integrity,
        "benchmarks_preview": [
            {
                "issue_number": b["issue_number"],
                "task_id": b["task_id"],
                "title": b["title"],
                "oracle_passed": b["oracle"]["counts"].get("passed", 0),
                "nop_summary": b["nop"]["summary"],
                "mutants_killed": b["mutants_killed"],
                "mutants_total": b["mutants_total"],
                "generation_mode": b["generation_mode"],
                "local_runtime_verified": b["local_runtime_verified"],
                "direct_docker_verified": b["direct_docker_verified"],
                "harbor_runtime_verified": b["harbor_runtime_verified"],
                "regression_reference_summary": b["regression"]["reference_summary"],
            }
            for b in benchmarks
        ],
        "rejected_summary": rejected,
        "live_ai_evidence": live_ai,
        "runs_summary": [
            {
                "run_id": r["run_id"],
                "dir_name": r["dir_name"],
                "provider_id": r["provider_id"],
                "model_id": r["model_id"],
                "execution_mode": r["execution_mode"],
                "counts": r["counts"],
                "integrity_verified": r["integrity_verified"],
            }
            for r in runs
        ],
        "repo_intel_summary": intel.get("summary", {}),
        "provider_readiness": readiness,
    }
