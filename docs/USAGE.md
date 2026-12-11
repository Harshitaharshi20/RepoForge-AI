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

## 2. Implemented Command: `discover` (`IMPLEMENTED`, `VERIFIED`)

Discover developer feature demand from GitHub issues or replay deterministically from a saved snapshot:

```powershell
# Live GitHub REST API collection (VERIFIED bounded run on pallets/click; default issues mode)
.\.venv\Scripts\python.exe -m repoforge discover --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --state all --max-issues 200 --max-pages 5

# Search API collection mode (`is:issue` + `repo:owner/repo` validated; VERIFIED bounded live run on pallets/click)
.\.venv\Scripts\python.exe -m repoforge discover --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --collection-mode search --state open --max-issues 200 --max-pages 5 --snapshot-out artifacts/demand_search_open/github_snapshot.json --candidates-out artifacts/demand_search_open/candidates.json --review-out artifacts/demand_search_open/review_required.json --rejected-out artifacts/demand_search_open/rejected.json --report reports/demand_search_open.md

# Offline replay from saved snapshot (VERIFIED byte-identical; writes separate outputs without touching original artifacts)
.\.venv\Scripts\python.exe -m repoforge discover --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --from-snapshot artifacts/demand/github_snapshot.json --candidates-out artifacts/demand_v2_1/candidates.json --review-out artifacts/demand_v2_1/review_required.json --rejected-out artifacts/demand_v2_1/rejected.json --report reports/demand_report_v2_1.md
```

### Options

| Option | Default | Description |
| --- | --- | --- |
| `--repo PATH` | Required | Path to target Git repository worktree root |
| `--expected-head SHA` | `None` | 40-char hex commit SHA enforced pre-scan and post-write |
| `--remote TEXT` | `origin` | Git remote name used to resolve GitHub `owner/repo` |
| `--github-repo TEXT` | `None` | Explicit `owner/repo` override |
| `--collection-mode` | `issues` | Collection endpoint: `issues` (`/repos/{owner}/{repo}/issues`) or `search` (`/search/issues` with `is:issue`) |
| `--state` | `open` | Issue state filter (`open`, `closed`, `all`) |
| `--max-issues INT` | `100` | Maximum non-PR issues to collect (Search API caps accessible results at `1,000`) |
| `--max-pages INT` | `5` | Maximum GitHub REST API pages to fetch |
| `--from-snapshot PATH` | `None` | Replay offline from a saved `github_snapshot.json` (no network calls; protected against overwrite) |
| `--snapshot-out PATH` | `artifacts/demand/github_snapshot.json` | Raw snapshot JSON output (live mode) |
| `--candidates-out PATH` | `artifacts/demand/candidates.json` | Accepted feature candidates JSON output |
| `--review-out PATH` | `artifacts/demand/review_required.json` | Borderline/conflicted/triage requirements requiring human review |
| `--rejected-out PATH` | `artifacts/demand/rejected.json` | Rejected/excluded requirements JSON output |
| `--report PATH` | `reports/demand_report.md` | Markdown demand summary report output |
| `--allow-custom-output-dir` | `False` | Allow outputs outside `artifacts/` and `reports/` (safety guards remain active) |

See [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md).
