# RepoForge AI — Data Contracts

All persisted JSON artifacts are backed by Pydantic v2 models with deterministic field ordering and explicit schema/engine identifiers.

---

## 1. Engine 01 Contract: `RepoIndex` (`IMPLEMENTED`, `VERIFIED`)

- **Artifact**: `artifacts/repo_index.json`
- **Source Model**: `RepoIndex` in [repoforge/intel/models.py](../repoforge/intel/models.py#L221-L241)
- **Identifiers**: `schema_version = "1.0.0"`, `engine = "repoforge-intel-v1"`

| Top-Level Field | Type | Description |
| --- | --- | --- |
| `repo_name`, `repo_root` | `str` | Package/repo name and resolved POSIX host path |
| `coverage_disclaimer` | `str` | Explicit disclaimer that mappings are static heuristics |
| `integrity` | `IntegrityVerification` | `before` & `after` `GitStateSnapshot`, `IntegrityDiff`, `expected_head` check |
| `config` | `ProjectConfig` | Parsed `pyproject.toml` metadata, layout (`src`/`flat`/`unknown`), paths, warnings |
| `packages` | `list[str]` | Sorted top-level tracked Python packages |
| `modules` | `list[ModuleNode]` | Sorted modules with line counts, symbols, `__all__`, `__getattr__`, imports |
| `import_graph` | `list[ImportEdge]` | Directed internal imports (`is_relative`, `is_type_checking`, `lineno`) |
| `tests` | `list[TestFileInfo]` | Classified test files (`pytest`, `conftest`, `typing_check`, `helper`) & test cases |
| `test_mappings` | `list[TestTargetMapping]` | Heuristic mappings with `mapping_method`, `confidence`, `supporting_evidence`, `is_runtime_coverage: false` |
| `parse_errors`, `warnings` | `list[...]` | Recorded syntax/read errors and path/symlink warnings |
| `summary` | `IndexSummary` | Deterministic aggregate counts and `unmapped_source_modules` |

---

## 2. Engine 02 Contracts (`PROPOSED`)

Defined in [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md); not yet implemented in Python:

| Artifact | Engine Marker | Deterministic Across Replay? | Key Contract Guarantees |
| --- | --- | --- | --- |
| `artifacts/demand/github_snapshot.json` | `repoforge-demand-snapshot-v1` | Snapshot payload is immutable once saved | Separates `retrieved_at` from canonical `issues`; binds `snapshot_fingerprint` to `owner`, `repo`, and canonical raw records |
| `artifacts/demand/candidates.json` | `repoforge-demand-v1` | **Yes** (no `retrieved_at` inside candidate records) | Stable `candidate_id`, `IssueProvenance`, `DemandClassification`, `DuplicateLink`s, `DemandScoreBreakdown`, `novelty_status="pending"`, `feasibility_status="pending"` |
| `artifacts/demand/rejected.json` | `repoforge-demand-v1` | **Yes** | Preserves non-feature/ambiguous/duplicate records with explicit `rejection_reason` |
| `reports/demand_report.md` | `# Developer Demand Mining Report v1` | **Yes** | Summarizes counts, scores, duplicate links, and disclaimers |

---

## 3. Downstream Contracts (Engines 03–09 — `PLANNED`)

- **Engine 03**: `FeasibilityReport` / updated candidate verdicts (`novelty_status`, `feasibility_status`, repository evidence).
- **Engine 04**: `TaskSpecification` (problem statement, constraints, acceptance criteria, pinned baseline SHA).
- **Engine 05–06**: `ReferencePatchBundle` (isolated patch diff + safety scan).
- **Engine 07–08**: `ValidationReport` (fail-before / pass-after / mutation checks).
- **Engine 09**: Harbor task directory bundle (`task.yaml` / Dockerfile / tests / solution).
