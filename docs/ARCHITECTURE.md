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
│   ├── cli.py                # Click CLI (`analyze` IMPLEMENTED; `discover` PROPOSED)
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
│   └── demand/               # Engine 02 (PROPOSED — directory does not exist yet)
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

### Planned Layers (`PROPOSED` / `PLANNED`)

- **`repoforge.demand`** (`PROPOSED`): GitHub REST collector, offline snapshot store, deterministic classifier, deduplicator, and scorer.
- **Engines 03–09** (`PLANNED`): Novelty/feasibility, task synthesis, isolated reference solver, safety/isolation sandbox, test generator, verification runner, and Harbor packager.

---

## 4. Architecture Diagrams

- Overall system architecture: [assets/system_architecture.mmd](assets/system_architecture.mmd)
- Pipeline flow: [assets/task_factory_pipeline.mmd](assets/task_factory_pipeline.mmd)
- Evidence chain: [assets/evidence_chain.mmd](assets/evidence_chain.mmd)
- Repository protection workflow: [assets/repository_protection_workflow.mmd](assets/repository_protection_workflow.mmd)
