# RepoForge AI — Demand-to-Code Evidence Chain (`SYNTHESIS.md`)

Diagram source: [assets/evidence_chain.mmd](assets/evidence_chain.mmd)

---

## 1. Concept (`PROPOSED` / `PLANNED`)

The **Demand-to-Code Evidence Chain** is RepoForge AI's signature traceability mechanism connecting real developer demand to verified, Harbor-packaged coding tasks without fabricated claims or hidden prompt leaks.

---

## 2. Chain Links

| Link | Stage | Artifact Evidence | Status |
| --- | --- | --- | --- |
| 1. Repository Grounding | Engine 01 | `baseline_head_sha`, tracked file SHA-256s, `ModuleNode`, `SymbolInfo`, `TestTargetMapping` | `IMPLEMENTED`, `VERIFIED` |
| 2. Developer Demand | Engine 02 | `owner`, `repo`, `issue_number`, `url`, `labels`, `created_at`, `updated_at`, `snapshot_fingerprint` | `PROPOSED` |
| 3. Novelty & Feasibility | Engine 03 | Cross-check proof that feature is absent on baseline & feasible | `PLANNED` |
| 4. Task Specification | Engine 04 | Requirements + acceptance criteria referencing public behavior only | `PLANNED` |
| 5. Reference Implementation | Engines 05–06 | Isolated patch diff + safety scan report | `PLANNED` |
| 6. Independent Verification | Engines 07–08 | Fail-before / pass-after logs, regression pass, mutation kill evidence | `PLANNED` |
| 7. Harbor Bundle | Engine 09 | Reproducible container task package | `PLANNED` |

---

## 3. Traceability Invariants

- Every downstream object carries upstream IDs (`baseline_head_sha`, `snapshot_fingerprint`, `candidate_id`).
- Speculation is never promoted to fact: Engine 01 marks test links `is_runtime_coverage: false`, and Engine 02 leaves `novelty_status="pending"` and `feasibility_status="pending"`.
