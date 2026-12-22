import pytest

from homeward.common.retry import backoff_delays, retry


def test_backoff_schedule_matches_java_policy():
    assert backoff_delays() == [1.0, 2.0, 4.0, 8.0]


def test_retries_until_success():
    calls = []
    sleeps = []

    @retry(exceptions=(ConnectionError,), sleep=sleeps.append)
    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError("temporary")
        return "ok"

    assert flaky() == "ok"
    assert len(calls) == 3
    assert sleeps == [1.0, 2.0]


def test_gives_up_after_max_attempts():
    sleeps = []

    @retry(exceptions=(ConnectionError,), max_attempts=3, sleep=sleeps.append)
    def always_fails():
        raise ConnectionError("down")

    with pytest.raises(ConnectionError):
        always_fails()
    assert sleeps == [1.0, 2.0]


def test_other_exceptions_are_not_retried():
    @retry(exceptions=(ConnectionError,), sleep=lambda _: None)
    def broken():
        raise KeyError("bug")

    with pytest.raises(KeyError):
        broken()
