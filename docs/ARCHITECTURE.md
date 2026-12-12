# RepoForge AI — System Architecture

---

## 1. Architectural Principles

1. **Read-Only Grounding**: Target repositories under `target/` are strictly read-only inputs. Mutating reference implementations (Phase 5) will occur only in isolated clones/branches/containers.
2. **Evidence Over Assumption**: Every inferred link (`TestTargetMapping`, planned `DemandClassification`, planned `DuplicateLink`) carries explicit method, supporting evidence, confidence score, and non-overclaiming disclaimers.
3. **Deterministic Core**: Pure local static analysis and deterministic rules are decoupled from network collection and future LLM-assisted synthesis steps.
4. **Fail-Closed Safety Guards**: Pre-analysis output validation, clean-baseline enforcement, path containment, and post-write SHA-256 checks halt execution on violations.

---

## 2. Workspace & Package Layout

```text
RepoForgeAI/
├── AGENTS.md                 # Central agent rules and reading workflow
├── CHANGELOG.md              # Release & milestone history
├── README.md                 # Quickstart & setup guide
├── pyproject.toml            # Build config (setuptools) & pytest config
├── repoforge/
│   ├── __init__.py           # Package version (0.1.0)
│   ├── __main__.py           # `python -m repoforge` entry point
│   ├── cli.py                # Click CLI (`analyze`, `discover`, `assess`, `generate` IMPLEMENTED)
│   ├── intel/                # Engine 01 (IMPLEMENTED, VERIFIED)
│   │   ├── ast_indexer.py
│   │   ├── config_parser.py
│   │   ├── engine.py
│   │   ├── errors.py
│   │   ├── git_inspector.py
│   │   ├── models.py
│   │   ├── output_guard.py
│   │   ├── reporter.py
│   │   └── test_mapper.py
│   ├── demand/               # Engine 02 (IMPLEMENTED, VERIFIED)
│   │   ├── classifier.py
│   │   ├── deduplicator.py
│   │   ├── engine.py
│   │   ├── errors.py
│   │   ├── github_client.py
│   │   ├── models.py
│   │   ├── remote.py
│   │   ├── reporter.py
│   │   └── scorer.py
│   ├── assess/               # Engine 03 (IMPLEMENTED, VERIFIED)
│   │   ├── baseline_reader.py
│   │   ├── diversity.py
│   │   ├── engine.py
│   │   ├── errors.py
│   │   ├── feasibility.py
│   │   ├── models.py
│   │   ├── novelty.py
│   │   ├── provenance.py
│   │   └── reporter.py
│   └── generate/             # Engine 04 (IMPLEMENTED, VERIFIED offline)
│       ├── context_builder.py
│       ├── engine.py
│       ├── errors.py
│       ├── gate.py
│       ├── models.py
│       ├── prompt_builder.py
│       ├── provenance.py
│       ├── providers.py
│       ├── reporter.py
│       └── validator.py
├── tests/                    # Automated unit & integration tests (IMPLEMENTED)
├── docs/                     # Documentation system (engines, ADRs, Mermaid sources)
├── target/click/             # Pinned Click 8.5.1 read-only target checkout
├── artifacts/                # Generated JSON artifacts (gitignored)
└── reports/                  # Generated reports + preserved baseline.txt
```

---

## 3. Component Boundaries

### Implemented Layer: `repoforge.intel` (`IMPLEMENTED`, `VERIFIED`)

1. **`output_guard.py`**: Validates output paths pre-analysis against `repo_root`, `target/`, protected files/dirs, symlinks/junctions, and unrelated file overwrites.
2. **`git_inspector.py`**: Runs sanitized, timeout-bounded `git --no-optional-locks` commands; enforces worktree root, clean working tree, and `--expected-head`; hashes tracked regular files (`SHA-256`) and records symlink metadata (`120000` + OS links) without following external targets.
3. **`config_parser.py`**: Reads tracked `pyproject.toml`, rejects escaping config paths with warnings, and falls back to tracked-file layout heuristics.
4. **`ast_indexer.py`**: Parses eligible tracked `.py` files under discovered source roots into `ModuleNode`, `SymbolInfo`, `ImportEdge`, and `reexport_map`.
5. **`test_mapper.py`**: Classifies tracked test files (`pytest`, `conftest`, `typing_check`, `helper`) and derives heuristic `TestTargetMapping` entries.
6. **`engine.py` & `reporter.py`**: Coordinates pre/post integrity checks and writes deterministic JSON and Markdown outputs atomically (`tempfile` + `os.replace`).

### Implemented Layer: `repoforge.demand` (`IMPLEMENTED`, `VERIFIED`)

- Resolves GitHub remotes, runs bounded Issues and Search API collection or `--from-snapshot` replay, applies multi-signal `2.1.0` classification with 3-way routing (`candidates.json`, `review_required.json`, `rejected.json`), detects duplicate links, and scores transparently.

### Implemented Layer: `repoforge.assess` (`IMPLEMENTED`, `VERIFIED`)

1. **`provenance.py`**: Verifies `RepoIndex`, `CandidateManifest`, and `ReviewRequiredManifest` records against authentic raw `GitHubSnapshot` entries, deduplicates canonically across snapshots, and flags conflicting snapshot records.
2. **`baseline_reader.py`**: Reads eligible tracked `.py`, test, typing, changelog, and doc files within containment and size/count bounds without executing or importing target code.
3. **`novelty.py`, `feasibility.py`, `diversity.py`, `engine.py`, `reporter.py`**: Extract structured requirements, evaluate evidence-backed novelty, static feasibility, feature scope, and 7-axis task diversity, and write 6 deterministic JSON manifests plus `novelty_feasibility_report.md` atomically.

### Implemented Layer: `repoforge.generate` (`IMPLEMENTED`, `VERIFIED` offline)

1. **`provenance.py` & `context_builder.py`**: Cross-verifies Phase 1–3 inputs against raw snapshots and live Git HEAD, converts verified human inputs into frozen `StableContractClause` contracts (keeping legacy `1.0.0`/`1.1.0` positional scope strict without silent broadening), forwards non-empty `assessment_constraints`, and extracts bounded safe tracked source/test excerpts (`EV-*` IDs & SHA-256 excerpt hashes) without executing target code.
2. **`prompt_builder.py` & `providers.py`**: Serializes compact versioned untrusted-data prompts (`gen-prompt-v1.2.0`, stripping redundant schema `title` annotations, omitting internal `excerpt_fingerprint` hashes, and enforcing `--max-prompt-chars` / `--max-request-bytes`) and dispatches through `AIProvider` (`MockProvider`, strict version-bound `ReplayProvider` + read-only `inspect_historical_package()`, or stdlib `GeminiHTTPProvider`).
3. **`coverage.py`, `validator.py`, `gate.py`, `engine.py`, `reporter.py`**: Validates schema (`1.2.0`), tracked paths/lines/symbols, connected `evidence_ids_used`, excerpt hashes, 4-category provenance, AC → `TestScenarioPlan` consistency, `StructuredConstraintBinding` → `ConstraintVerificationPlan` linkage, assumption/question overlap, and deterministic `ContractCoverageMatrix`; enforces 3-way quality gating (`approved_for_test_generation | review_required | rejected`, `runtime_verified=false`); and writes staged packages under `artifacts/tasks/<task-id>/<generation-id>/` with final `COMPLETE.json`.

### Planned Layers (`PLANNED`)

- **Engines 05–09** (`PLANNED`): Isolated reference solver, safety/isolation sandbox, test generator, verification runner, and Harbor packager.

---

## 4. Architecture Diagrams

- Overall system architecture: [assets/system_architecture.mmd](assets/system_architecture.mmd)
- Pipeline flow: [assets/task_factory_pipeline.mmd](assets/task_factory_pipeline.mmd)
- Evidence chain: [assets/evidence_chain.mmd](assets/evidence_chain.mmd)
- Repository protection workflow: [assets/repository_protection_workflow.mmd](assets/repository_protection_workflow.mmd)
