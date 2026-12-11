# ADR-0008: GitHub Snapshot Caching and Offline Replay

- **Status**: `IMPLEMENTED`, `VERIFIED` (live snapshot capture and byte-identical offline replay verified across Phase 2 & 2.1)

## Context
Live GitHub REST API responses change continuously over time (timestamps, new comments, issue state changes) and are subject to rate limits. Downstream task generation and automated testing require deterministic, reproducible candidate extraction.

## Decision
Persist immutable raw GitHub API responses separately from normalized processing records in `artifacts/demand/github_snapshot.json`, bind `snapshot_fingerprint` (SHA-256) to repository identity (`owner`, `repo`) and canonical raw issue content, isolate `retrieved_at` from deterministic candidate outputs (`candidates.json`, `rejected.json`, `demand_report.md`), and support `--from-snapshot` offline replay that rejects snapshots from mismatched repositories.

## Alternatives Considered
- **Processing live API responses in memory without saving raw snapshots** *(Newly evaluated alternative)*: Rejected because results could not be replayed offline or audited for provenance.
- **Embedding `retrieved_at` inside candidate records** *(Newly evaluated alternative)*: Rejected because it breaks byte-identical deterministic replay.

## Consequences
- Mocked offline tests and offline `--from-snapshot` replay work deterministically without network access or rate limits.
- Current GitHub issue state is clearly separated from historical baseline evidence (`cf19179e...`).

## Trade-Offs
- Cached snapshots reflect issue state at retrieval time until refreshed intentionally.

## Supporting Evidence
- [docs/engines/02_DEMAND_MINING.md](../engines/02_DEMAND_MINING.md)
- [docs/DATA_CONTRACTS.md](../DATA_CONTRACTS.md)
