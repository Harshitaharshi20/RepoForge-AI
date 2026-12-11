# RepoForge AI — CLI Usage Guide

---

## 1. Implemented Command: `analyze` (`IMPLEMENTED`, `VERIFIED`)

Analyze a clean Git-tracked Python repository read-only and emit structured repository intelligence:

```powershell
.\.venv\Scripts\python.exe -m repoforge analyze --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

### Options

| Option | Default | Description |
| --- | --- | --- |
| `--repo PATH` | Required | Path to target Git repository worktree root |
| `--out PATH` | `artifacts/repo_index.json` | Output path for JSON repository index |
| `--report PATH` | `reports/repo_intel_v1.md` | Output path for Markdown summary report |
| `--expected-head SHA` | `None` | 40-char hex commit SHA enforced pre-scan and post-write |
| `--strict-syntax` | `False` | Exit non-zero if any tracked `.py` file fails AST parsing |
| `--allow-custom-output-dir` | `False` | Allow outputs outside `artifacts/` and `reports/` (safety guards remain active) |

---

## 2. Planned Command: `discover` (`PROPOSED` — Not Yet Implemented)

*Planned interface for Phase 2 (Developer Demand Mining Engine v1); running this command at checkpoint `4c02a88` is not supported yet:*

```powershell
# PLANNED — NOT YET IMPLEMENTED
.\.venv\Scripts\python.exe -m repoforge discover --repo target/click
```

Planned options include `--expected-head`, `--remote`, `--github-repo`, `--state`, `--max-issues`, `--from-snapshot`, `--snapshot-out`, `--candidates-out`, `--rejected-out`, `--report`, and `--allow-custom-output-dir`. See [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md).
