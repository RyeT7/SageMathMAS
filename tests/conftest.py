import pytest

from sagecell_client import select_runner
from verifier import new_claim


def make_claim(kind, objects, vars=("x",), domain="real", assumptions=(), claim_id="t"):
    claim, _problems = new_claim(kind, objects, vars=vars, domain=domain, assumptions=assumptions, claim_id=claim_id)
    return claim


@pytest.fixture(scope="session")
def sage():
    runner = select_runner()
    try:
        out, err = runner("print(1 + 1)", 60)
    except Exception as e:
        pytest.skip(f"Sage runner unavailable: {e}")
    if "2" not in out:
        pytest.skip(f"Sage runner unavailable: {err[-200:]}")
    return runner
