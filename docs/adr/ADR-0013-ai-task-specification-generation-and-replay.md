# ADR-0013: Provider-Independent AI Task Specification Generation and Deterministic Replay

- **Status**: `IMPLEMENTED`, `VERIFIED` offline (`MockProvider`, deterministic `ReplayProvider`, mocked `GeminiHTTPProvider`, synthetic non-Click suite, and offline Click `#3022` case study verified; live Gemini execution `NOT_VERIFIED` awaiting credentials and `--allow-live`)

## Context
Phases 1–3 use strictly static AST, Git, TOML, and deterministic rules. Phase 4 introduces LLM-assisted coding task specification synthesis without sacrificing auditability, repository safety, prompt-injection defense, zero-dependency packaging (`pyproject.toml` unchanged), or deterministic offline reproducibility. Because repeated live LLM calls cannot be guaranteed identical, downstream validation and re-execution must separate recorded-response replay from live inference.

## Decision
1. Define a provider-independent `AIProvider` protocol (`GenerationRequest` / `GenerationResponse`) with three implementations: `MockProvider`, deterministic offline `ReplayProvider`, and stdlib HTTPS `GeminiHTTPProvider` (`https://generativelanguage.googleapis.com` allowlist only, no redirects, `x-goog-api-key` read at call time from `GEMINI_API_KEY`, bounded retries, byte/token limits, secret scrubbing via `_redact_provider_text`).
2. Never default CLI execution (`python -m repoforge generate`) to a network/paid provider; require explicit `--provider gemini --model ... --allow-live`.
3. Cross-verify all Phase 1–3 inputs before invoking a provider, assemble bounded read-only baseline context (`32,000` chars / `8` source files / `4` test files) with receiver-aware call/attribute/monkeypatch expansion, `unresolved_calls` recording, stopword/token-boundary test function ranking, `EV-*` coordinates and SHA-256 excerpt fingerprints, and serialize untrusted issue/code data in explicit `<UNTRUSTED_*>` blocks (`gen-prompt-v1.1.0`).
4. Enforce strict Pydantic validation (`GeneratedTaskDraft` `extra="forbid"`, `schema_version = "1.1.0"`), 4-category provenance (`directly_stated`, `repository_derived` with verified repo evidence, `inferred_design_suggestion`, `human_approved_decision` strictly bound by `applies_to_requirement_ids`), plus deterministic reference, path, line-range, symbol, excerpt-hash, anti-patch-leak, and quality-gate ownership (`approved_for_test_generation | review_required | rejected`) independently of model claims (`build_human_design_decisions_file` for canonical human decisions).
5. Publish staged packages under `artifacts/tasks/<task-id>/<generation-id>/` with `COMPLETE.json` written last, separating `ProviderExecutionMetadata` (`is_replay`, `latency_ms`, `mode_label`) from canonical reproducible outputs (`task_spec.json`, `instruction.md`, `acceptance_criteria.json`, `test_plan.json`, `evidence.json`, `validation.json`).

## Alternatives Considered
- **Installing vendor AI SDKs (`google-genai`, `openai`, `anthropic`)** *(Newly evaluated alternative)*: Rejected for Phase 4 to obey zero dependency expansion in `pyproject.toml` and keep full control over HTTP hosts, redirects, byte caps, and secret scrubbing.
- **Letting the AI model approve its own requirements/disposition** *(Newly evaluated alternative)*: Rejected because unverified inferred precedence choices (e.g., `NO_COLOR` vs `FORCE_COLOR`) must remain `review_required` until resolved via a versioned, fingerprint-bound `HumanDesignDecisionsFile`.

## Consequences
- `tests/generate/` and the offline `#3022` mock case studies verify deterministic replay, prompt-injection containment, generic receiver-aware context/provenance hardening (`acme/widgetpkg`), and quality gating (`a6279a2e65d2` `1.0.0` preserved; `2a5f21541310` `1.1.0` → `review_required`) without touching `target/click` (`cf19179e...`) or preserved Phase 1–3 evidence.
- Live Gemini generation remains cleanly gated behind `GEMINI_API_KEY` + explicit `--allow-live`.

## Supporting Evidence
- [docs/engines/04_TASK_GENERATION.md](../engines/04_TASK_GENERATION.md)
- [artifacts/tasks/task-pallets-click-3022/2a5f21541310/validation.json](../../artifacts/tasks/task-pallets-click-3022/2a5f21541310/validation.json)
