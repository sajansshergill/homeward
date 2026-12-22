# ADR 0003: SCD Type 2 for travelers

## Status

Accepted

## Context

Traveler details change over time: contact information, region and loyalty tier. Reports about past trips should be able to use the traveler attributes that applied at the time, and audits need to see how a record changed. Traveler identity is also split between Oracle and the SQL Server loyalty system.

## Decision

Store `silver.traveler` as a slowly changing dimension of type 2.

- Oracle travelers and loyalty members are unified through `silver.traveler_key_map`. A member is matched by its Oracle reference in any of the formats `T-000123`, `123` and `TRV123`, and otherwise by normalized email. Members that match neither are kept separately as loyalty-only travelers.
- Each version has `effective_from`, `effective_to`, `is_current`, `version` and `scd_hash`.
- The current version has `effective_to = 9999-12-31T00:00:00`.
- When a tracked attribute changes, the current version is closed at the load time and a new version is inserted.
- Tracked attributes are name, email, phone, birth date, home region, loyalty member, tier, points balance and deletion flag.
- Reapplying unchanged input creates no new versions.
- A traveler missing from a later load has its current version closed.
- On Databricks, the same changes are applied with Delta `MERGE`.
- `gold.dim_traveler` carries the version history, and facts join to the current version.

## Consequences

- History of traveler changes is preserved and auditable.
- Current-state queries filter on `is_current`.
- Reconciliation of travelers compares current versions with the legacy travelers.
- The dimension grows with each change.
