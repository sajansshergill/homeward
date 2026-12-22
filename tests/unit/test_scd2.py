from homeward.harmonization.scd2 import HIGH_DATE, apply_scd2, current_rows, merge_scd2_sql

TRACKED = ["email", "tier"]


def row(key, email, tier="BRONZE"):
    return {"traveler_key": key, "email": email, "tier": tier}


def test_initial_load_creates_current_versions():
    history = apply_scd2([], [row("T1", "a@x.com"), row("T2", "b@x.com")], "traveler_key", TRACKED, "2024-01-01T00:00:00")
    assert len(history) == 2
    assert all(r["is_current"] and r["effective_to"] == HIGH_DATE and r["version"] == 1 for r in history)


def test_change_closes_old_version_and_opens_new_one():
    first = apply_scd2([], [row("T1", "a@x.com")], "traveler_key", TRACKED, "2024-01-01T00:00:00")
    second = apply_scd2(first, [row("T1", "new@x.com")], "traveler_key", TRACKED, "2024-02-01T00:00:00")
    assert len(second) == 2
    old, new = sorted(second, key=lambda r: r["version"])
    assert old["is_current"] is False and old["effective_to"] == "2024-02-01T00:00:00"
    assert new["is_current"] is True and new["email"] == "new@x.com"
    assert new["effective_from"] == "2024-02-01T00:00:00" and new["version"] == 2


def test_reapplying_same_input_is_idempotent():
    first = apply_scd2([], [row("T1", "a@x.com")], "traveler_key", TRACKED, "2024-01-01T00:00:00")
    again = apply_scd2(first, [row("T1", "a@x.com")], "traveler_key", TRACKED, "2024-03-01T00:00:00")
    assert again == first


def test_untracked_changes_do_not_create_versions():
    first = apply_scd2([], [dict(row("T1", "a@x.com"), note="x")], "traveler_key", TRACKED, "2024-01-01T00:00:00")
    again = apply_scd2(first, [dict(row("T1", "a@x.com"), note="y")], "traveler_key", TRACKED, "2024-03-01T00:00:00")
    assert len(again) == 1


def test_missing_records_are_closed_when_requested():
    first = apply_scd2([], [row("T1", "a@x.com"), row("T2", "b@x.com")], "traveler_key", TRACKED, "2024-01-01T00:00:00")
    second = apply_scd2(first, [row("T1", "a@x.com")], "traveler_key", TRACKED, "2024-02-01T00:00:00",
                        delete_missing=True)
    assert [r["traveler_key"] for r in current_rows(second)] == ["T1"]


def test_merge_sql_targets_current_rows():
    staged, merge = merge_scd2_sql("homeward.silver.traveler", "incoming", "traveler_key", TRACKED)
    assert "MERGE INTO homeward.silver.traveler" in merge
    assert "t.is_current = true" in merge
    assert "UNION ALL" in staged
