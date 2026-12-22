"""Golden vectors shared with extractor/src/test/java/com/homeward/extractor/RowHasher.java."""

from decimal import Decimal

from homeward.common.hashing import canonicalize, python_row_hash, row_hash_input, spark_row_hash


def test_nulls_use_the_shared_token():
    assert python_row_hash({"b": None, "a": "1"}) == (
        "a8736db1b04327ec3a30efeca696147846d3bb370d1d6267199432210edc40c4")
    assert row_hash_input({"b": None, "a": "1"}) == "a=1|b=\u2205"


def test_canonicalized_row_matches_java_vector():
    row = {"BOOKING_ID": Decimal("42"), "AMOUNT": Decimal("12.50"), "CURRENCY": "USD", "NOTE": None}
    canonical = canonicalize(row)
    assert canonical["amount"] == "12.5"
    assert canonical["booking_id"] == "42"
    assert python_row_hash(row) == "b59ab98d2e8554e02f2516c805c05d9def9572373ee4272af5dca4c7ded12510"


def test_column_order_does_not_change_hash():
    assert python_row_hash({"a": "1", "b": "2"}) == python_row_hash({"B": "2", "A": "1"})


def test_decimals_are_normalized():
    assert canonicalize({"x": Decimal("100.00")})["x"] == "100"
    assert canonicalize({"x": Decimal("0.00")})["x"] == "0"
    assert canonicalize({"x": Decimal("1E+3")})["x"] == "1000"


def test_subset_of_columns():
    assert python_row_hash({"a": "1", "b": "2", "c": "3"}, columns=["a", "b"]) == python_row_hash({"a": "1", "b": "2"})


def test_spark_hash_matches_python(spark):
    df = spark.createDataFrame([("1", None), ("42", "USD")], ["a", "b"])
    hashes = {r["a"]: r["row_hash"] for r in spark_row_hash(df).collect()}
    assert hashes["1"] == python_row_hash({"a": "1", "b": None})
    assert hashes["42"] == python_row_hash({"a": "42", "b": "USD"})
