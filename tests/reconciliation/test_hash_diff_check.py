from homeward.common.hashing import python_row_hash
from homeward.reconciliation.checks.hash_diff_check import fingerprint_check, hash_diff_check
from homeward.reconciliation.checks.key_completeness_check import key_completeness_check

LEGACY = [
    {"id": "1", "amount": "10.00", "currency": "USD"},
    {"id": "2", "amount": "20.00", "currency": "EUR"},
    {"id": "3", "amount": "30.00", "currency": "USD"},
]


def project(row):
    return {"id": row["id"], "amount": row["amount"], "currency": row["currency"]}


def diff(target, excluded=None):
    return hash_diff_check("payments", LEGACY, target, "id", project, project, excluded)


def test_identical_rows_pass():
    assert diff([dict(r) for r in LEGACY]).passed


def test_changed_record_is_flagged_with_columns():
    target = [dict(r) for r in LEGACY]
    target[1]["amount"] = "21.00"
    result = diff(target)
    assert not result.passed
    [change] = [d for d in result.diffs if d["diff_type"] == "CHANGED"]
    assert change["key"] == "2"
    assert change["columns"] == "amount"


def test_missing_and_extra_records():
    target = [dict(LEGACY[0]), dict(LEGACY[1]), {"id": "4", "amount": "1.00", "currency": "USD"}]
    result = diff(target)
    kinds = {(d["key"], d["diff_type"]) for d in result.diffs}
    assert kinds == {("3", "MISSING"), ("4", "EXTRA")}


def test_duplicate_record_is_flagged():
    result = diff([dict(r) for r in LEGACY] + [dict(LEGACY[0])])
    assert result.details["duplicate"] == 1


def test_excluded_keys_are_ignored():
    assert diff([dict(LEGACY[0]), dict(LEGACY[1])], excluded={"3"}).passed


def test_key_completeness_reports_orphans():
    target = [dict(LEGACY[0]), dict(LEGACY[1]), dict(LEGACY[1]), {"id": "9"}]
    result = key_completeness_check("payments", LEGACY, target, "id")
    assert not result.passed
    assert result.details["missing_in_target"] == 1
    assert result.details["extra_in_target"] == 1
    assert result.details["duplicate_in_target"] == 1


def test_fingerprint_check_detects_changed_bronze_value():
    bronze = [{"id": "1", "amount": "10.00", "_run_id": "r"}, {"id": "2", "amount": "99.00", "_run_id": "r"}]
    fingerprints = [
        {"key": "1", "row_hash": python_row_hash({"id": "1", "amount": "10.00"})},
        {"key": "2", "row_hash": python_row_hash({"id": "2", "amount": "20.00"})},
    ]
    result = fingerprint_check("payments", fingerprints, bronze, "id")
    assert not result.passed
    assert [d["key"] for d in result.diffs] == ["2"]
