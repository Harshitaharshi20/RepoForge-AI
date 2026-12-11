# ADR-0007: Real Developer Demand Mining via GitHub REST API

- **Status**: `IMPLEMENTED`, `VERIFIED` (Issues API and Search API bounded live runs + offline replay verified)

## Context
Hackathon Track 1 requires genuine, non-bug-fix developer feature challenges grounded in a real open-source project (`pallets/click`) with verifiable provenance rather than synthetic LLM-invented prompts.

## Decision
Implement Engine 02 (`repoforge.demand`) using Python stdlib `urllib.request` against GitHub's REST `/repos/{owner}/{repo}/issues` API (excluding PRs), resolving `owner/repo` from Git remote, applying deterministic 7-category classification, preserving near-duplicate links without silently dropping distinct requirements, and scoring demand transparently without LLM calls.

## Alternatives Considered
- **Adding `requests` / `httpx` or `PyGithub` dependencies** *(Newly evaluated alternative)*: Rejected for Phase 2 to preserve zero new external dependencies in `.venv`.
- **LLM-based issue classification in Engine 02** *(Newly evaluated alternative)*: Rejected in favor of deterministic, auditable rules with explicit evidence and `ambiguous` fallback.

## Consequences
- Zero new third-party dependencies.
- `GITHUB_TOKEN` support remains optional, strictly scoped to approved GitHub API hosts (validated on pagination URLs and redirects), and never persisted or logged.
- `novelty_status` and `feasibility_status` remain `"pending"` until Engine 03.

## Trade-Offs
- Deterministic label/keyword rules may route poorly-labeled genuine requests to `ambiguous` rather than risking false feature acceptance.

## Supporting Evidence
- [docs/engines/02_DEMAND_MINING.md](../engines/02_DEMAND_MINING.md)
- `git -C target/click remote -v` → `https://github.com/pallets/click.git`
