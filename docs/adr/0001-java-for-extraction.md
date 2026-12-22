# ADR 0001: Java and Spring Batch for extraction

## Status

Accepted

## Context

The legacy databases are Oracle, SQL Server and PostgreSQL. Extraction must read large tables in bounded memory, survive connection failures, resume after the process stops, and produce files with control information that reconciliation can verify. The reservations team already operates JVM services and JDBC drivers for all three databases.

## Decision

Build the extractor as a Java 17 Spring Boot application using Spring Batch.

- Each table is read with keyset paging ordered by its business key.
- Spring Batch stores the last committed key and chunk index in its job repository, kept in a file-based H2 database, so a failed execution resumes from the last committed chunk.
- Chunk files are named by chunk index and written through temporary files, so rewriting a chunk replaces the earlier file.
- Transient read failures use exponential backoff.
- Each table produces fingerprint files and a manifest with row counts, checksums and source control totals.
- A REST API starts runs and reports status.

Landing files are gzipped JSON Lines containing canonical text values. This keeps the representation identical to the values used for row hashing and is readable by Spark without extra libraries. `ParquetChunkWriter` can write the same canonical rows as Parquet when a consumer requires that format.

## Consequences

- Restarts do not duplicate landed rows.
- Reconciliation can verify files against manifests and fingerprints.
- The extractor has its own runtime and deployment, separate from Databricks jobs.
- Canonical formatting must remain identical between Java and Python. Shared golden test vectors enforce this.
