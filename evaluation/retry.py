import random
import time


def is_rate_limit(exc):
    return getattr(exc, "status_code", None) == 429 or type(exc).__name__ == "RateLimitError"


TRANSIENT = ("APIConnectionError", "APITimeoutError", "InternalServerError", "TimeoutError")


def is_transient(exc):
    """A rate limit, a dropped connection or a 5xx: retrying the same request can succeed."""
    status = getattr(exc, "status_code", None)
    return is_rate_limit(exc) or type(exc).__name__ in TRANSIENT or (isinstance(status, int) and status >= 500)


def wait_seconds(exc, attempt, base=2.0, cap=120.0):
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    try:
        return min(float(headers.get("retry-after")), cap)
    except (TypeError, ValueError):
        return min(base * 2 ** attempt, cap) + random.uniform(0, 1)


def with_backoff(call, attempts=6, sleep=time.sleep, cap=120.0):
    """Run call(); on a transient error wait (Retry-After or exponential) and retry. Other errors propagate.
    attempts=None retries transient errors forever."""
    attempt = 0
    while True:
        try:
            return call()
        except Exception as exc:
            if not is_transient(exc) or attempt == (attempts or 0) - 1:
                raise
            sleep(wait_seconds(exc, attempt, cap=cap))
            attempt += 1
