# ADR 0002: Hash-based reconciliation

## Status

Accepted

## Context

Finance requires proof that no booking or payment was lost, duplicated or altered. Row counts and totals can match while individual records differ, for example when two errors cancel each other out. Comparing every column of every row directly is expensive to report and hard to summarize.

## Decision

Compare records by business key using SHA-256 hashes over canonical column values.

The hash input is `col=value|col=value|...`, with columns sorted by name and null values written as U+2205.

Two levels are used:

1. The extractor writes a fingerprint for every source row, hashed over all source columns in canonical text form. Reconciliation recomputes the hash from bronze and compares it with the fingerprint.
2. For each domain, legacy and target rows are projected onto the same comparable columns after documented normalization. Their hashes are compared per key. Differences are classified as missing, extra, changed or duplicate.

Hash comparison runs together with row counts, financial sums per currency and month, and key completeness.

## Consequences

- Any changed value in a compared column changes the hash and is reported with the affected columns.
- Results are compact, and samples of differences are stored in `recon.recon_diffs`.
- Normalization rules must be identical on both sides of each comparison.
- Java and Python implementations share golden hash vectors in their tests.
