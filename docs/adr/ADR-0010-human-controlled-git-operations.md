# ADR-0010: Human-Controlled Git Operations

- **Status**: `PROPOSED`

## Context
RepoForge AI's core principle is *AI proposes. RepoForge verifies. Developers remain in control.* Automated agents and future product workflows (commit structuring, PR preparation, merge-conflict assistance) must never silently rewrite Git history or push unreviewed changes.

## Decision
All workspace Git mutations (`commit`, `push`, `merge`, `tag`) and any future Git collaboration automation require explicit human approval after verification results and generated diffs/reports are reviewed. Target repositories under `target/` remain strictly read-only.

## Alternatives Considered
- **Automatic committing/pushing upon green test runs** *(Newly evaluated alternative)*: Rejected to prevent unreviewed commits, premature history pollution, or accidental remote pushes.

## Consequences
- Every milestone concludes with test/integrity reporting and waits for human review before committing.
- Establishes the safety contract for future post-hackathon Git collaboration features.

## Trade-Offs
- Adds an explicit human approval gate before commits.

## Supporting Evidence
- [AGENTS.md](../../AGENTS.md) (Rule 6: No unrequested Git mutations)
- [docs/VISION.md](../VISION.md)
- [docs/RELEASING.md](../RELEASING.md)
