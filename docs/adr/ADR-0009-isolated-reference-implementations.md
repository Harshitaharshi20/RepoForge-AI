# ADR-0009: Isolated Reference Implementations

- **Status**: `PROPOSED`

## Context
Engines 05, 07, and 08 must apply reference patches and execute generated feature/regression test suites against Click `8.5.1`, while `target/click` must remain permanently unmodified at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`.

## Decision
Execute all mutating reference implementations (`Engine 05`) and verification runs (`Engine 08`) inside ephemeral isolated clones/worktrees or network-isolated Docker containers (`Engine 06`) initialized from the pinned baseline, exporting unified `reference.patch` diffs rather than modifying `target/click`.

## Alternatives Considered
- **Creating temporary branches inside `target/click` and checking out back to baseline** *(Newly evaluated alternative)*: Rejected because any interrupted run or untracked artifact would pollute `target/click` and violate strict read-only target guarantees.

## Consequences

- The local offline implementation uses disposable copies of pinned tracked files. Class-qualified method edits and explicitly authorized keyword-only constructor flags use the same scope checks as the reference patch exporter. See [Engine 05](../engines/05_REFERENCE_IMPLEMENTATION.md).
- `target/click` remains clean and untouched across the entire pipeline.
- Isolated Docker execution maps directly into Engine 09 Harbor packaging.

## Trade-Offs
- Requires container/clone setup overhead per verified task.

## Supporting Evidence
- [docs/engines/05_REFERENCE_IMPLEMENTATION.md](../engines/05_REFERENCE_IMPLEMENTATION.md)
- [docs/engines/06_CODE_SAFETY_ISOLATION.md](../engines/06_CODE_SAFETY_ISOLATION.md)
- [AGENTS.md](../../AGENTS.md)
