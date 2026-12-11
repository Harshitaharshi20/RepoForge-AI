# Engine 02: Developer Demand Mining Engine v1

## 1. Purpose
Automatically discover genuine developer feature requests from GitHub for a target repository, preserve raw API snapshots for offline replay, and convert them into deterministic, traceable `FeatureCandidate` records for Engine 03—without calling LLMs or modifying the target repository.

## 2. Current Implementation Status
`IMPLEMENTED`, `VERIFIED` (Issues API live + offline replay verified; Phase 2.1 adaptive classifier `2.1.0`, 3-way routing, offline comparative replay, and bounded live Search API `--collection-mode search --state open` + replay verified). Package: `repoforge.demand`, CLI: `python -m repoforge discover`.

## 3. Inputs
- Clean local Git repository (`--repo target/click`) analyzed read-only via Engine 01 (`RepoIndex`).
- Git remote (`git remote get-url origin` or `--github-repo owner/repo`).
- Live GitHub REST API issues (`--collection-mode [issues|search]`, `--state`, `--max-issues`, `--max-pages`, optional `GITHUB_TOKEN`) **or** saved offline snapshot (`--from-snapshot PATH`).

## 4. Outputs
- `artifacts/demand/github_snapshot.json` (raw GitHub issue records + retrieval metadata)
- `artifacts/demand/candidates.json` (accepted feature/enhancement candidates)
- `artifacts/demand/review_required.json` (borderline, conflicted, or uncertain-triage requirements for human review)
- `artifacts/demand/rejected.json` (excluded/ambiguous/duplicate records with reasons)
- `reports/demand_report.md` (human-readable Markdown summary)

## 5. Responsibilities
- Resolve GitHub `owner` and `repo` from Git remote.
- Collect open/closed issues via GitHub REST API (`/repos/{owner}/{repo}/issues` default, or `/search/issues` with `is:issue` and validated `repo:{owner}/{repo}` query binding) with explicit max-issue and **max-page limits**, excluding pull requests (`"pull_request"` key) and tracking Search API 1,000-result caps / `incomplete_results`.
- Validate pagination `Link` URLs and HTTP redirects; **never** send `GITHUB_TOKEN` credentials to an unapproved host.
- Preserve **raw GitHub API issue records separately from normalized processing records**.
- Bind `snapshot_fingerprint` (SHA-256) to **repository identity** (`owner`, `repo`) and relevant snapshot content; **reject offline snapshots belonging to unrelated repositories**.
- Classify developer intent into 7 categories (`feature_request`, `enhancement`, `bug_fix`, `documentation`, `question`, `maintenance`, `ambiguous`) using deterministic multi-signal `2.1.0` rules (`LabelAnalysis` distinguishing intent, component context, rejection, triage, and unknown labels; precision-hardened text patterns), and route separately into 3 dispositions (`accepted`, `review_required`, `rejected`); never claim heuristic confidence is a calibrated statistical probability, and never auto-reject merely for `closed`, `stale`, `unlabeled`, or `duplicate`.
- Detect exact, normalized-title, and deterministic text duplicates while **preserving near-duplicate relationships without automatically discarding distinct requirements**.
- Score demand transparently using **only demand signals actually collected** (never claim non-maintainer comment counts unless individual comments have been collected).
- **Distinguish current issue metadata from historical baseline evidence** (`target/click` `8.5.1` pinned at `cf19179e...`), keeping `novelty_status="pending"` and `feasibility_status="pending"`.
- Extend output protection (`output_guard.py`) to also protect `docs/` and `CHANGELOG.md`.

## 6. Non-Responsibilities
- Never performs novelty or feasibility verification (`novelty_status` and `feasibility_status` MUST remain `"pending"`).
- Never generates code, patches, or tasks.
- Never calls LLM APIs.
- Never executes or interprets untrusted GitHub issue text as instructions.

## 7. Dependencies
- Reuses `repoforge.intel` (`analyze_repository`, `validate_repo_directory`, `verify_post_write_integrity`, `output_guard`).
- Python stdlib (`urllib.request`, `urllib.parse`, `json`, `hashlib`, `difflib`, `re`, `datetime`) + `pydantic`, `click`, `rich`. No new third-party dependencies required.

## 8. Data Contracts
- `GitHubSnapshot` (`raw_issues` preserved separately from normalized processing records; `owner`, `repo`, `snapshot_fingerprint`, `retrieved_at`, `collection_mode`, `search_total_count`, `search_incomplete_results`).
- `ClassifierMetadata` (`classifier_version`, `classification_strategy`, `acceptance_threshold`, `config_fingerprint`, `snapshot_fingerprint`, `baseline_head_sha`) on `2.1.0` output manifests.
- `FeatureCandidate` (`candidate_id`, `IssueProvenance`, `repo_provenance`, `DemandClassification`, `DuplicateLink`s, `DemandScoreBreakdown`, `novelty_status="pending"`, `feasibility_status="pending"`).
- `RejectedRequirement` (`candidate_id`, `IssueProvenance`, `DemandClassification`, `rejection_reason`, `duplicate_links`).

## 9. Processing Workflow
1. Validate all 4 output destinations via extended `output_guard` (blocking `target/`, `docs/`, `CHANGELOG.md`, `reports/baseline.txt`, `.gitignore`, etc.).
2. Run Engine 01 `analyze_repository` on `--repo` to obtain clean `RepoIndex` provenance (`baseline_head_sha`, modules).
3. Resolve `owner/repo` from Git remote (or `--github-repo`).
4. Either fetch bounded pages from GitHub REST API (validating pagination URLs/redirects & protecting `GITHUB_TOKEN`) and save raw `github_snapshot.json`, **or** load `--from-snapshot`, validate `owner/repo` match, and verify `snapshot_fingerprint`.
5. Normalize raw records into processing models without mutating raw records; filter PRs; classify deterministically; cluster/link duplicates; score using collected signals only; sort deterministically.
6. Write `candidates.json`, `review_required.json`, `rejected.json`, and `demand_report.md` atomically (after `validate_output_path_set` with `protected_input_paths` blocking input snapshot overwrites), then run `verify_post_write_integrity`.

## 10. Failure Handling
- Rate limits (`403`/`429`), invalid/unapproved redirect or pagination hosts, timeouts, missing remotes, mismatched offline snapshot repository identity, and corrupted snapshot fingerprints raise typed `DemandError` subclasses with token-redacted messages.

## 11. Security Considerations
- **Credential protection**: `GITHUB_TOKEN` sent only to approved GitHub API hosts (`api.github.com`); stripped from redirects to unapproved hosts; never written to disk, logs, or error strings.
- **Untrusted data**: Issue titles, descriptions, and labels treated strictly as inert data; control characters sanitized; Markdown alerts/tables escaped on report output.
- **Target protection**: Zero writes inside `target/`; `docs/` and `CHANGELOG.md` added to protected paths.

## 12. Acceptance Criteria
- Complete offline mocked test suite passes before any live GitHub collection is executed.
- Offline `--from-snapshot` replay yields byte-identical `candidates.json`, `review_required.json`, `rejected.json`, and `demand_report.md`.
- Target repository `HEAD` and tracked SHA-256 hashes remain identical before and after `discover`.

## 13. Testing Strategy
- **Mandatory pre-live gate**: Mocked `urllib` responses and `tmp_path` Git fixture repos covering pagination, max-page limits, redirect/host validation, PR exclusion, rate limits, HTTP errors, missing fields, classification, duplicate linking, replay determinism, snapshot repo-mismatch rejection, output safety (`docs/`, `CHANGELOG.md`, `target/`), and `GITHUB_TOKEN` non-leakage.
- Live integration test against `pallets/click` executed only after offline mocked tests pass and live API access is approved.

## 14. Known Limitations
- Rule-based classification cannot capture all nuanced unlabeled issues (e.g., `#3652` missing explicit phrasing cues) and may route blank templated issues with `invalid` triage labels (`#3497`) into `review_required`; measured ground-truth precision/recall awaits a human-annotated dataset.
- GitHub `/issues` counts PRs in page size (high-PR repos hit `--max-pages` before `--max-issues`), while `/search/issues` avoids PRs at query level (`is:issue`) but enforces a `1,000`-result API cap and stricter rate limits (historical sharding `PLANNED`, not yet implemented; live `state=open` single-page Search verified, multi-page/`1,000`-cap verified via offline mocks only).
- Without per-issue `/comments` requests, maintainer vs. non-maintainer comment breakdown is unavailable and must not be claimed.
- Live issue state reflects current GitHub metadata rather than Click `8.5.1` historical state (resolved in Engine 03).

## 15. Related Documentation
- [SPEC.md](../SPEC.md), [DATA_CONTRACTS.md](../DATA_CONTRACTS.md), [ADR-0007](../adr/ADR-0007-real-developer-demand-mining.md), [ADR-0008](../adr/ADR-0008-github-snapshot-caching-and-offline-replay.md), [ADR-0011](../adr/ADR-0011-adaptive-classification-and-three-way-routing.md).
