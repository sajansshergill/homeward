from homeward.reconciliation.checks.financial_sum_check import financial_sum_check, group_sums

LEGACY = [
    {"id": "1", "amount": "100.00", "currency": "USD", "paid_at": "2024-03-01T10:00:00"},
    {"id": "2", "amount": "50.50", "currency": "USD", "paid_at": "2024-03-15T10:00:00"},
    {"id": "3", "amount": "200.00", "currency": "EUR", "paid_at": "2024-04-01T10:00:00"},
]


def check(target, **kwargs):
    return financial_sum_check("payments", LEGACY, target, amount="amount", legacy_date="paid_at",
                               target_date="paid_at", key="id", **kwargs)


def test_matching_sums_pass():
    result = check([dict(r) for r in LEGACY])
    assert result.passed
    assert str(result.legacy_value) == "350.50"


def test_groups_are_currency_and_month():
    groups = group_sums(LEGACY, "amount", "currency", "paid_at", "id")
    assert str(groups["USD|2024-03"][0]) == "150.50"
    assert groups["EUR|2024-04"][1] == 1


def test_one_cent_difference_fails():
    target = [dict(r) for r in LEGACY]
    target[0]["amount"] = "100.01"
    result = check(target)
    assert not result.passed
    assert result.diffs[0]["key"] == "USD|2024-03"


def test_wrong_currency_fails_even_when_total_is_equal():
    target = [dict(r) for r in LEGACY]
    target[2]["currency"] = "USD"
    result = check(target)
    assert not result.passed
    assert {d["key"] for d in result.diffs} == {"EUR|2024-04", "USD|2024-04"}


def test_control_totals_from_source_are_verified():
    totals = [{"grp": "USD|2024-03", "metric": "amount", "val": "150.5", "cnt": 2},
              {"grp": "EUR|2024-04", "metric": "amount", "val": "199", "cnt": 1}]
    result = check([dict(r) for r in LEGACY], control_totals=totals)
    assert not result.passed
    assert any(d["diff_type"] == "CONTROL_TOTAL_MISMATCH" for d in result.diffs)
