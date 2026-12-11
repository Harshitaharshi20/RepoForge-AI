# ADR-0001: Deterministic AST-Based Repository Analysis

- **Status**: `IMPLEMENTED`, `VERIFIED`

## Context
Repository Intelligence Engine v1 needs a fast, local, reproducible way to map Python packages, classes, functions, methods, signatures, decorators, `__all__` exports, internal import edges, and test structures without executing untrusted target code or calling external LLM APIs.

## Decision
Use Python's standard-library `ast` module and `tomllib` in `repoforge.intel` (`ast_indexer.py`, `config_parser.py`, `test_mapper.py`) with deterministic sorting across all files, symbols, edges, and mappings.

## Alternatives Considered
- **Dynamic import / runtime inspection (`importlib`, `inspect`)**: Rejected because executing target module top-level code risks side effects, environment dependency failures, and non-deterministic behavior.
- **External LLM summarization during indexing** *(Newly evaluated alternative)*: Rejected due to non-determinism, latency, external API dependency, and hallucination risk for file/symbol names.

## Consequences
- Zero external runtime dependencies added beyond `click`, `pydantic`, and `rich`.
- Re-running `analyze_repository` on the same host produces byte-identical JSON (`test_deterministic_serialization`).

## Trade-Offs
- Static AST parsing cannot resolve runtime-computed exports inside dynamic `__getattr__` functions or runtime monkeypatching (`has_dynamic_getattr` is flagged instead).

## Supporting Evidence
- [repoforge/intel/ast_indexer.py](../../repoforge/intel/ast_indexer.py)
- [tests/test_config_and_ast.py](../../tests/test_config_and_ast.py) (`test_deterministic_serialization`)
- [reports/repo_intel_v1.md](../../reports/repo_intel_v1.md) (`17` modules, `684` symbols, `0` parse errors on Click `8.5.1`)
