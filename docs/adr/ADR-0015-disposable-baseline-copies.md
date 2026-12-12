# ADR-0015 — Disposable baseline copies

## Decision

For the local fail-before check, copy the clean target's regular tracked files to an owned temporary directory after verifying its pinned HEAD. Check each copied file against the original SHA-256. Accept only new pytest files within indexed test roots and construct the exported unified diff from those additions. Remove the owned directory when the run exits and compare the original Git state and hashes again.

This workspace supports reviewed offline fixtures and leaves Git metadata in the original checkout. It provides application-level path and integrity controls. Container execution and reference-patch application remain future work under ADR-0009.
