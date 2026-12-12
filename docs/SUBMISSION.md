# RepoForge AI — Hackathon Submission Readiness

**Status**: `PLANNED`

---

## Submission Checklist

| Deliverable | Target | Status |
| --- | --- | --- |
| Engine 01: Repository Intelligence v1 | `repoforge.intel` + `artifacts/repo_index.json` | `IMPLEMENTED`, `VERIFIED` |
| Engine 02: Developer Demand Mining v1 | `repoforge.demand` + `artifacts/demand*/*.json` | `IMPLEMENTED`, `VERIFIED` |
| Engine 03: Novelty & Feasibility | `repoforge.assess` + `artifacts/assessment*/*.json` | `IMPLEMENTED`, `VERIFIED` |
| Engine 04–06: Task Spec, Isolated Reference & Safety | Scoped task specs + isolated reference patches | `PLANNED` |
| Engine 07–08: Tests, Regression & Mutation Validation | Fail-before / pass-after + mutation checks | `PLANNED` |
| Engine 09: Harbor Packaging | Single-step Docker layout | Click #3022 exported and regenerated. Harbor smoke tests pending. |
| Validated Feature Tasks (>= 5) | At least 5 distinct validated Click feature tasks | `PLANNED` |
| Documentation & Evidence Chain | `docs/`, `CHANGELOG.md`, `AGENTS.md`, `README.md` | `IN_PROGRESS` |

## Candidate shortlist for human review

The preserved combined pool contains two eligible tasks, including #3022, and 17 tasks routed to review. These recommendations retain those dispositions. Novelty and feasibility are static findings. [Assessment report](../reports/novelty_feasibility_v1_1.md)

| Candidate | Request and baseline evidence | Proposed scope and testability | Decisions to review |
| --- | --- | --- | --- |
| [#2683](https://github.com/pallets/click/issues/2683) | Interpolate the invoked command path in help and epilog. `Command.format_help_text` and `format_epilog` lack this interpolation at the baseline. Eligible, novel, and statically feasible. | Help rendering in `click.core`. Compare nested or renamed invocations through `CliRunner` and preserve existing literal text. | Whether to include the suggested version placeholder, how to handle missing versions or unknown placeholders, and how literal percent text should behave. |
| [#1428](https://github.com/pallets/click/issues/1428) | Reject existing paths when the caller wants a new path. `click.Path` can require existence and constrain file type, and lacks the requested rejection of existing paths. Partially implemented and conditional. | Path validation in `click.types`; use temporary files and directories for deterministic positive and negative cases. | Choose the opt-in API and its interaction with `exists`, plus policies for symlinks and inaccessible paths. Preserve compatibility with existing callers. |
| [#2771](https://github.com/pallets/click/issues/2771) | Parse arbitrary-length option values with a non-whitespace separator. `Option._validate` explicitly rejects `nargs=-1`, and an existing test asserts it. Novel and conditional. | Option validation and token conversion, starting in `click.core`; test parsing and errors through `CliRunner` and preserve the existing default guard where applicable. | Separator rules, empty elements, quoting and whitespace, repeated options, and type-conversion failures. |
| [#3788](https://github.com/pallets/click/issues/3788) | Add hidden positional arguments, analogous to hidden options. `Option` supports `hidden`, while `Argument.__init__` lacks it and its help-record path returns a row. Partially implemented and conditional. | Argument visibility and help formatting in `click.core`; verify help output and that parsing still receives the argument. Small scope with existing help fixtures. | Whether hiding covers usage, errors, completion or introspection, and what it means for required hidden arguments. |
