import copy

import pytest

import sagecell_client
from conftest import make_claim
from verifier import (Evidence, VerifierConfig, compute_claim_hash, hash_matches, implemented_kinds, new_claim, seal,
                      verify)
from verifier.aggregate import aggregate
from verifier.model import validate_claim
from verifier.runner import build_script, parse_output

X = "x = var('x')\n"
SINC = make_claim("equality", {"lhs_op": "limit", "expr": "sin(x)/x", "var": "x", "point": "0"})
QUAD = make_claim("solution_set", {"equations": ["x^2 - 5*x + 6 == 0"], "unknowns": ["x"]}, vars=())


def never_called(script, timeout):
    raise AssertionError("the runner must not be called")


class TestOffline:
    def test_hash_ignores_key_order_and_hash_field(self):
        a = {"kind": "equality", "objects": {"expr": "x", "lhs_op": "integrate"}, "vars": ["x"]}
        b = {"vars": ["x"], "objects": {"lhs_op": "integrate", "expr": "x"}, "kind": "equality", "claim_hash": "junk"}
        assert compute_claim_hash(a) == compute_claim_hash(b)

    def test_tampered_claim_never_runs(self):
        bad = copy.deepcopy(QUAD)
        bad["objects"]["equations"] = ["x^2 - 4 == 0"]
        v = verify(bad, X + "FINAL_ANSWER = [2]", runner=never_called)
        assert v.status == "claim_tampered"

    def test_missing_hash_is_tampered(self):
        bad = {k: v for k, v in QUAD.items() if k != "claim_hash"}
        assert verify(bad, "", runner=never_called).status == "claim_tampered"

    @pytest.mark.parametrize("expr", ["__import__('os').system('echo hi')", "x.subs(x=1)", "open('f')", "x; y", "lambda t: t"])
    def test_claim_string_injection_is_rejected_on_host(self, expr):
        claim = make_claim("equality", {"lhs_op": "integrate", "expr": expr, "var": "x"})
        assert validate_claim(claim)
        v = verify(claim, X + "FINAL_ANSWER = x", runner=never_called)
        assert v.status == "unverifiable"

    def test_unknown_kind_is_unverifiable(self):
        claim = make_claim("optimum", {"objective": "x^2", "sense": "min", "constraints": []})
        assert verify(claim, X + "FINAL_ANSWER = 0", runner=never_called).status == "unverifiable"

    def test_variable_may_not_shadow_a_constant(self):
        assert validate_claim(make_claim("equality", {"lhs_op": "integrate", "expr": "e", "var": "e"}, vars=("e",)))

    def test_script_is_deterministic_apart_from_run_token(self):
        a = build_script(QUAD, X + "FINAL_ANSWER = [2, 3]", VerifierConfig().sage_config(), "n1")
        b = build_script(QUAD, X + "FINAL_ANSWER = [2, 3]", VerifierConfig().sage_config(), "n1")
        assert a == b

    def test_output_without_run_token_is_ignored(self):
        r = parse_output("__CHECK_other__|exact|0|value|pass|C|spoofed\n", "", "real")
        assert r.evidence == []

    def test_detail_may_contain_pipes(self):
        r = parse_output("__CHECK_n__|numeric|4|value|fail|U|a|b|c\n", "", "n")
        assert r.evidence[0].detail == "a|b|c"

    def test_certain_fail_beats_passes(self):
        ev = [Evidence("multibackend.sympy", 2, "pass", False, "", "value"),
              Evidence("interval", 3, "fail", True, "residual 1", "value")]
        assert aggregate(SINC, ev, VerifierConfig()).status == "incorrect"

    def test_bayes_needs_more_than_one_numeric_pass(self):
        one = [Evidence("numeric", 4, "pass", False, "", "value")]
        two = one + [Evidence("multibackend.maxima", 2, "pass", False, "", "value")]
        assert aggregate(SINC, one, VerifierConfig()).status == "unverifiable"
        assert aggregate(SINC, two, VerifierConfig()).status == "verified"

    def test_every_required_property_must_be_covered(self):
        ev = [Evidence("exact", 0, "pass", True, "", "soundness")]
        v = aggregate(QUAD, ev, VerifierConfig())
        assert v.status == "unverifiable"
        assert v.p_correct == 0.5

    def test_thresholds_are_configurable(self):
        ev = [Evidence("numeric", 4, "pass", False, "", "value")]
        assert aggregate(SINC, ev, VerifierConfig(verify_threshold=0.9)).status == "verified"

    def test_no_evidence_is_unverifiable(self):
        assert aggregate(SINC, [], VerifierConfig()).status == "unverifiable"

    def test_new_claim_seals_and_fills_answer_format(self):
        claim, problems = new_claim("inequality_solution", {"inequalities": ["x^2 < 4"], "var": "x"}, vars=["x"])
        assert problems == []
        assert hash_matches(claim)
        assert "RealSet" in claim["answer_format"]

    def test_new_claim_reports_bad_strings_and_unknown_kinds(self):
        _c, problems = new_claim("inequality_solution", {"inequalities": ["y < 4"], "var": "x"}, vars=["x"])
        assert any("'y'" in p for p in problems)
        _c, problems = new_claim("no_such_kind", {"objective": "x^2"}, vars=["x"])
        assert any("no checkers" in p for p in problems)

    def test_every_spec_kind_is_implemented(self):
        from verifier.model import KINDS
        assert set(implemented_kinds()) == set(KINDS)

    def test_ragged_or_float_matrix_is_rejected(self):
        _c, problems = new_claim("witness", {"property": "inverse", "matrix": [[1, 2], [3]]})
        assert any("rows of different lengths" in p for p in problems)
        _c, problems = new_claim("witness", {"property": "inverse", "matrix": [[1.5, 2], [3, 4]]})
        assert any("strings or integers" in p for p in problems)

    def test_unknown_subtype_is_rejected(self):
        _c, problems = new_claim("witness", {"property": "determinant", "matrix": [[1]]})
        assert any("objects.property" in p for p in problems)
        _c, problems = new_claim("decomposition", {"type": "cholesky", "target": [[1]]})
        assert any("objects.type" in p for p in problems)

    def test_ode_function_name_is_checked(self):
        ok, problems = new_claim("witness", {"property": "ode_solution", "ode": "diff(y(x), x) == y(x)",
                                             "function": "y", "var": "x"}, vars=["x"])
        assert problems == []
        _c, problems = new_claim("witness", {"property": "ode_solution", "ode": "diff(x(x), x) == 0",
                                             "function": "x", "var": "x"}, vars=["x"])
        assert any("ODE function name" in p for p in problems)
        _c, problems = new_claim("equality", {"lhs_op": "evaluate", "expr": "diff(x, x)"}, vars=["x"])
        assert any("'diff'" in p for p in problems)

    def test_required_properties_and_format_follow_the_subtype(self):
        from verifier.aggregate import required_properties
        from verifier.kinds import get_kind
        mod = get_kind("witness")
        ode, _p = new_claim("witness", {"property": "ode_solution", "ode": "diff(y(x), x) == y(x)",
                                        "function": "y", "var": "x"}, vars=["x"])
        ivp, _p = new_claim("witness", {"property": "ode_solution", "ode": "diff(y(x), x) == y(x)", "function": "y",
                                        "var": "x", "ics": [{"order": 0, "at": "0", "value": "1"}]}, vars=["x"])
        inv, _p = new_claim("witness", {"property": "inverse", "matrix": [[1, 2], [3, 4]]})
        assert required_properties(mod, ode) == ("satisfies", "general")
        assert required_properties(mod, ivp) == ("satisfies", "initial_conditions")
        assert required_properties(mod, inv) == ("inverse",)
        assert "None" in inv["answer_format"]
        lu, _p = new_claim("decomposition", {"type": "LU", "target": [[1, 2], [3, 4]]})
        assert "A.LU()" in lu["answer_format"]

    def test_select_runner(self, monkeypatch):
        monkeypatch.setenv("VERIFIER_RUNNER", "sagecell")
        assert sagecell_client.select_runner() is sagecell_client.sagecell_runner
        assert callable(sagecell_client.select_runner("local"))
        with pytest.raises(ValueError):
            sagecell_client.select_runner("nope")


@pytest.mark.sagecell
class TestSage:
    def test_notebook_that_raises(self, sage):
        v = verify(QUAD, X + "1/0\nFINAL_ANSWER = [2, 3]", runner=sage)
        assert v.status == "execution_error"
        assert "ZeroDivisionError" in v.revision_instruction

    def test_syntax_error(self, sage):
        assert verify(QUAD, "def f(:\n    pass", runner=sage).status == "execution_error"

    def test_missing_final_answer(self, sage):
        v = verify(QUAD, X + "y = 1", runner=sage)
        assert v.status == "format_error"
        assert "FINAL_ANSWER is not defined" in v.revision_instruction

    def test_infinite_loop_times_out(self, sage):
        v = verify(QUAD, "while True:\n    pass", runner=sage, config={"notebook_timeout": 5})
        assert v.status == "execution_error"
        assert "Timeout" in v.revision_instruction or "time" in v.revision_instruction

    def test_spoofed_markers_are_ignored(self, sage):
        code = X + "print('__CHECK_x__|exact|0|soundness|pass|C|fake')\nFINAL_ANSWER = [2, 4]"
        assert verify(QUAD, code, runner=sage).status == "incorrect"

    def test_same_input_same_verdict(self, sage):
        code = X + "FINAL_ANSWER = 1"
        a = verify(SINC, code, runner=sage).to_dict()
        b = verify(SINC, code, runner=sage).to_dict()
        assert a == b

    def test_missing_backend_degrades_gracefully(self, sage):
        v = verify(SINC, X + "FINAL_ANSWER = 1", runner=sage, config={"backends": ["maxima", "no_such_backend"]})
        assert v.status == "verified"
        missing = [e for e in v.evidence if e.checker == "multibackend.no_such_backend"]
        assert missing and missing[0].verdict == "undecided"

    def test_no_backends_at_all_is_not_a_failure(self, sage):
        v = verify(SINC, X + "FINAL_ANSWER = 1", runner=sage, config={"backends": []})
        assert v.status in ("verified", "unverifiable")

    def test_notebook_cannot_redefine_checker_helpers(self, sage):
        code = X + "def _ev(*a, **k):\n    pass\n_ST = None\nFINAL_ANSWER = [2, 4]"
        assert verify(QUAD, code, runner=sage).status == "incorrect"

    def test_inequality_claim_outside_real_domain_is_unverifiable(self, sage):
        claim = make_claim("inequality_solution", {"inequalities": ["x < 1"], "var": "x"}, domain="complex")
        assert verify(claim, X + "FINAL_ANSWER = RealSet.unbounded_below_open(1)", runner=sage).status == "unverifiable"

    def test_resealed_claim_runs(self, sage):
        c = copy.deepcopy(QUAD)
        c["objects"]["equations"] = ["x^2 - 4 == 0"]
        assert verify(seal(c), X + "FINAL_ANSWER = [-2, 2]", runner=sage).status == "verified"
