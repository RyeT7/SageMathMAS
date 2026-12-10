import types

import pytest

from evaluation import retry


class RateLimitError(Exception):
    def __init__(self, headers=None):
        super().__init__("429")
        self.status_code = 429
        self.response = types.SimpleNamespace(headers=headers or {})


def test_retries_rate_limit_then_succeeds_honouring_retry_after():
    calls, waits = [], []

    def call():
        calls.append(1)
        if len(calls) < 3:
            raise RateLimitError({"retry-after": "7"})
        return "ok"

    assert retry.with_backoff(call, sleep=waits.append) == "ok"
    assert waits == [7.0, 7.0]


def test_other_errors_are_not_retried():
    calls = []

    def call():
        calls.append(1)
        raise ValueError("bad request")

    with pytest.raises(ValueError):
        retry.with_backoff(call, sleep=lambda s: None)
    assert len(calls) == 1


class APIConnectionError(Exception):
    pass


def test_retries_connection_errors_and_server_errors():
    unavailable = Exception("503")
    unavailable.status_code = 503
    queue = [APIConnectionError("Connection error."), unavailable, "ok"]

    def call():
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    assert retry.with_backoff(call, sleep=lambda s: None) == "ok"


def test_gives_up_after_attempts():
    with pytest.raises(RateLimitError):
        retry.with_backoff(lambda: (_ for _ in ()).throw(RateLimitError()), attempts=3, sleep=lambda s: None)


def test_attempts_none_retries_transient_forever_with_cap():
    calls, waits = [], []

    def call():
        calls.append(1)
        if len(calls) < 12:
            raise APIConnectionError("down")
        return "ok"

    assert retry.with_backoff(call, attempts=None, sleep=waits.append, cap=10.0) == "ok"
    assert len(waits) == 11 and max(waits) <= 11.0


def test_attempts_none_still_raises_non_transient():
    with pytest.raises(ValueError):
        retry.with_backoff(lambda: (_ for _ in ()).throw(ValueError("bad")), attempts=None, sleep=lambda s: None)
