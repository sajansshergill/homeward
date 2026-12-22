"""Apply expectations and split rows into valid and rejected sets."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from homeward.quality.expectations import Expectation, expectations_for


@dataclass
class ValidationResult:
    table: str
    valid: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.valid) + len(self.rejected)

    def failures_by_rule(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in self.rejected:
            for rule in row.get("_failed_rules", []):
                counts[rule] = counts.get(rule, 0) + 1
        return counts


def failed_rules(row: dict[str, Any], rules: Iterable[Expectation]) -> list[str]:
    return [rule.name for rule in rules if not rule.passes(row)]


def validate(table: str, rows: Iterable[dict[str, Any]], rules: list[Expectation] | None = None) -> ValidationResult:
    rules = expectations_for(table) if rules is None else rules
    result = ValidationResult(table=table)
    for row in rows:
        failures = failed_rules(row, rules)
        if failures:
            rejected = dict(row)
            rejected["_failed_rules"] = failures
            result.rejected.append(rejected)
        else:
            result.valid.append(dict(row))
    return result


def spark_validate(df, table: str, rules: list[Expectation] | None = None):
    """Split a Spark DataFrame with the same rules, evaluated through a pandas UDF-free map."""
    rules = expectations_for(table) if rules is None else rules
    from pyspark.sql import functions as F
    from pyspark.sql.types import ArrayType, StringType, StructField, StructType

    schema = StructType(list(df.schema.fields) + [StructField("_failed_rules", ArrayType(StringType()))])

    def check(iterator):
        import pandas as pd

        for batch in iterator:
            records = batch.to_dict("records")
            failures = []
            for record in records:
                clean = {k: (None if (isinstance(v, float) and v != v) else v) for k, v in record.items()}
                failures.append(failed_rules(clean, rules))
            out = batch.copy()
            out["_failed_rules"] = pd.Series(failures, index=batch.index, dtype=object)
            yield out

    checked = df.mapInPandas(check, schema=schema)
    valid = checked.filter(F.size("_failed_rules") == 0).drop("_failed_rules")
    rejected = checked.filter(F.size("_failed_rules") > 0)
    return valid, rejected
