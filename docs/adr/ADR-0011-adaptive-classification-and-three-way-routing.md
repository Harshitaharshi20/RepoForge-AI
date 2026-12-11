# ADR-0011: Adaptive Multi-Signal Classification and Three-Way Disposition Routing

- **Status**: `IMPLEMENTED`, `VERIFIED` (offline evaluation and bounded live Search API `pallets/click` `state=open` run + byte-identical replay verified)

## Context
Bounded live GitHub collection against `pallets/click` (`72` non-PR issues in `artifacts/demand/github_snapshot.json`) yielded `0` accepted feature candidates and `31` `ambiguous` issues under Engine 02 v1 because component/typing labels (`help output`, `typing`) lacked intent disambiguation, feature-request titles such as `"Native colorized help text"` and `"support @click.argument(hidden=True)"` were missed, incidental documentation references misrouted `"Support redirecting '--help' to a man page"` to `documentation`, and borderline issues lacked a human-review queue.

## Decision
1. Upgrade deterministic classification to `CLASSIFIER_VERSION = "2.1.0"` (`deterministic-multi-signal-v2.1`) combining labeled intent rules, component-neutral label analysis (`LabelAnalysis` distinguishing intent, component/platform context via generic terms + `RepoIndex` vocabulary, definitive rejection, uncertain triage, and unknown labels), precision-hardened title/body regex patterns, and conflict resolution while preserving acceptance threshold `0.60`.
2. Separate underlying developer intent (`DemandCategory`) from task suitability (`DemandDisposition`: `accepted`, `review_required`, `rejected`), writing a dedicated `review_required.json` manifest reconciled with `candidates.json` and `rejected.json`.
3. Never auto-reject issues merely for `closed`, `stale`, `unlabeled`, or `duplicate`, never label zero-signal issues as spam without explicit evidence, and explicitly disclaim that heuristic confidence is a rule score rather than a calibrated statistical probability.
4. Preserve `"issues"` as default `--collection-mode` while adding bounded `"search"` mode (`/search/issues` with strict `is:issue` + `repo:{owner}/{repo}` query validation, `1,000`-result cap tracking, and `incomplete_results` reporting).

## Alternatives Considered
- **Lowering `DEFAULT_MIN_ACCEPT_CONFIDENCE` below `0.60`** *(Newly evaluated alternative)*: Rejected because promoting low-confidence or conflicted issues directly to `accepted` risks polluting downstream benchmarks with bug reports.
- **Hardcoding Click-specific issue numbers or module-specific rules** *(Newly evaluated alternative)*: Rejected to preserve repository independence; component labels incorporate dynamic `RepoIndex` vocabulary alongside generic subsystem terms.
- **Replacing the Issues API client with Search API only** *(Newly evaluated alternative)*: Rejected for backward compatibility and because GitHub Search API imposes stricter rate limits and a `1,000`-result hard cap.

## Consequences
- Every processed issue receives exactly one reconciled disposition (`accepted + review_required + rejected == total_issues_processed`).
- Classifier versioning (`classifier_version`, `classification_strategy`, `acceptance_threshold`, `config_fingerprint`, `snapshot_fingerprint`, `baseline_head_sha`) is recorded in all three output manifests.
- `output_guard.validate_output_path_set` enforces distinct outputs across 4 paths (`candidates`, `review_required`, `rejected`, `report`, plus live `snapshot`) and blocks overwriting `--from-snapshot`.

## Trade-Offs
- Genuine feature requests lacking explicit phrasing cues (e.g., `"Automatically append ellipsis ('...') to metavars when 'multiple=True' in options"`, `#3652`) still route to `ambiguous` / `rejected`.
- Treating `"invalid"` as an uncertain triage label routes blank templated submissions carrying `"invalid"` (e.g., `#3497`) into `review_required` rather than auto-rejection.
- True classification precision/recall metrics remain unmeasured without a human-labeled ground-truth dataset.

## Supporting Evidence
- [repoforge/demand/classifier.py](../../repoforge/demand/classifier.py)
- [repoforge/demand/github_client.py](../../repoforge/demand/github_client.py)
- `artifacts/demand_v2_1/` offline replay against preserved `artifacts/demand/github_snapshot.json` (`4` accepted, `2` review_required, `66` rejected, `0` promoted bug fixes)
