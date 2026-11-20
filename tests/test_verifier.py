import pytest

from math_verifier import (
    FAIL_MARK,
    MARK,
    SUPPORTED_TYPES,
    build_script,
    checks_for,
    get_runner,
    parse_output,
    spec_hash,
    verify,
)

X = "x = var('x')\n"
INEQ = {"type": "inequality_solution", "vars": ["x"], "var": "x", "inequality": "abs((3-4*x)/7) > 3+2*x"}


def canned(*lines):
    out = "\n".join(lines)
    return lambda code: (out, "")


def check(name, status, exact="E", detail=""):
    return f"{MARK}|{name}|{status}|{exact}|{detail}"


class TestOffline:
    def test_spec_hash_ignores_key_order(self):
        a = {"type": "limit", "vars": ["x"], "function": "sin(x)/x", "point": "0"}
        b = {"point": "0", "function": "sin(x)/x", "vars": ["x"], "type": "limit"}
        assert spec_hash(a) == spec_hash(b)
        assert spec_hash(a) != spec_hash({**a, "point": "1"})

    def test_tampered_spec_never_runs(self):
        calls = []
        r = verify(X, INEQ, lambda code: calls.append(code) or ("", ""), expected_hash=spec_hash({**INEQ, "inequality": "x > 0"}))
        assert r.verdict == "spec_tampered"
        assert calls == []

    def test_matching_hash_runs(self):
        r = verify(X, INEQ, canned(check("final_answer_present", "PASS"), check("membership_matches_inequality", "PASS")),
                   expected_hash=spec_hash(INEQ))
        assert r.verdict == "math_verified"

    def test_build_script_is_deterministic(self):
        assert build_script(X, INEQ) == build_script(X, INEQ)
        assert build_script(X, INEQ) != build_script(X, {**INEQ, "inequality": "x > 0"})

    def test_notebook_code_is_embedded_as_literal(self):
        code = "x = var('x')\nFINAL_ANSWER = RealSet.open(0, 1)\ns = '''a\n  b'''"
        assert repr(code) in build_script(code, INEQ)

    def test_notebook_error_marker(self):
        r = parse_output(f"{FAIL_MARK}|ZeroDivisionError: rational division by zero\n", "")
        assert r.verdict == "execution_error"
        assert "ZeroDivisionError" in r.error

    def test_no_checks_is_execution_error(self):
        r = parse_output("", "Traceback: NameError")
        assert r.verdict == "execution_error"

    def test_unreachable_server_is_not_blamed_on_notebook(self):
        r = parse_output("", "SAGECELL_UNREACHABLE: timeout")
        assert r.verdict == "verifier_unavailable"
        assert "SAGECELL_UNREACHABLE" in r.error

    def test_ansi_codes_are_stripped(self):
        r = parse_output("", "\x1b[31mValueError\x1b[39m: boom")
        assert r.error == "ValueError: boom"

    def test_detail_may_contain_pipes(self):
        r = parse_output(check("limit", "FAIL", "N", "a|b|c") + "\n", "")
        assert r.checks[0].detail == "a|b|c"
        assert r.checks[0].exact is False

    @pytest.mark.parametrize("lines, verdict", [
        ([check("final_answer_present", "PASS"), check("a", "PASS"), check("b", "PASS")], "math_verified"),
        ([check("final_answer_present", "PASS"), check("a", "PASS"), check("b", "PASS", "N")], "numerically_verified"),
        ([check("final_answer_present", "PASS"), check("a", "PASS"), check("b", "SKIP")], "partially_verified"),
        ([check("final_answer_present", "PASS"), check("a", "SKIP")], "unverifiable"),
        ([check("final_answer_present", "PASS"), check("a", "PASS"), check("b", "FAIL")], "math_incorrect"),
        ([check("final_answer_present", "PASS"), check("a", "FAIL", "N")], "math_incorrect"),
        ([check("final_answer_present", "FAIL")], "format_error"),
        ([check("final_answer_present", "PASS"), check("final_answer_is_realset", "FAIL"), check("a", "FAIL")], "format_error"),
        ([check("final_answer_present", "PASS"), check("final_answer_is_realset", "PASS")], "unverifiable"),
    ])
    def test_verdicts(self, lines, verdict):
        assert parse_output("\n".join(lines), "").verdict == verdict

    def test_revision_instruction_names_failed_check(self):
        r = parse_output("\n".join([check("final_answer_present", "PASS"),
                                    check("membership_matches_inequality", "FAIL", "E", "x = -1: wrong")]), "")
        text = r.revision_instruction()
        assert "membership_matches_inequality" in text and "x = -1: wrong" in text

    def test_revision_instruction_for_format_error(self):
        r = parse_output(check("final_answer_present", "FAIL", "E", "FINAL_ANSWER not defined"), "")
        assert "FINAL_ANSWER" in r.revision_instruction()

    def test_unsupported_type_is_skipped(self):
        assert "unsupported_type" in checks_for({"type": "fourier_series"})
        assert "fourier_series" not in SUPPORTED_TYPES

    def test_unknown_runner_rejected(self):
        with pytest.raises(ValueError):
            get_runner("nope")


@pytest.fixture(scope="module")
def run():
    runner = get_runner()
    out, err = runner("print(1 + 1)")
    if "2" not in out:
        pytest.skip(f"Sage runner unavailable: {err[-200:]}")
    return runner


PROTOTYPE_CASES = [
    ("indef", {"type": "indefinite_integral", "vars": ["x"], "integrand": "x*sin(x)"},
     X + "FINAL_ANSWER = sin(x) - x*cos(x) + 5", X + "FINAL_ANSWER = x*cos(x)"),
    ("deriv", {"type": "derivative", "vars": ["x"], "function": "x^2*exp(x)"},
     X + "FINAL_ANSWER = diff(x^2*exp(x), x)", X + "FINAL_ANSWER = 2*x*exp(x)"),
    ("defint", {"type": "definite_integral", "vars": ["x"], "integrand": "exp(-x^2)", "lower": "0", "upper": "1"},
     X + "FINAL_ANSWER = integrate(exp(-x^2), x, 0, 1)", X + "FINAL_ANSWER = 0.8"),
    ("limit", {"type": "limit", "vars": ["x"], "function": "sin(x)/x", "point": "0"},
     X + "FINAL_ANSWER = limit(sin(x)/x, x=0)", X + "FINAL_ANSWER = 0"),
    ("solve", {"type": "solve_equation", "vars": ["x"], "var": "x", "equation": "x^2 - 5*x + 6 == 0"},
     X + "FINAL_ANSWER = solve(x^2-5*x+6==0, x)", X + "FINAL_ANSWER = [2]"),
    ("eigen", {"type": "eigen", "matrix": [[2, 1], [1, 2]]},
     "A = matrix(QQ,[[2,1],[1,2]])\nFINAL_ANSWER = A.eigenvectors_right()",
     "FINAL_ANSWER = [(3,[vector([1,1])],1),(1,[vector([1,1])],1)]"),
    ("linsys", {"type": "linear_system", "A": [[1, 2], [3, 4]], "b": [5, 6]},
     "FINAL_ANSWER = matrix(QQ,[[1,2],[3,4]]).solve_right(vector([5,6]))", "FINAL_ANSWER = [-4, 4]"),
    ("inverse", {"type": "matrix_inverse", "matrix": [[1, 2], [3, 4]]},
     "FINAL_ANSWER = matrix(QQ,[[1,2],[3,4]]).inverse()", "FINAL_ANSWER = matrix(QQ,[[4,-2],[-3,1]])"),
    ("diag", {"type": "diagonalization", "matrix": [[2, 1], [1, 2]]},
     "FINAL_ANSWER = matrix(QQ,[[2,1],[1,2]]).eigenmatrix_right()",
     "FINAL_ANSWER = (diagonal_matrix([3,1]), matrix([[1,1],[-1,1]]))"),
    ("ode", {"type": "ode", "vars": ["x"], "residual": "diff(Y, x, 2) + Y",
             "ics": [["Y.subs(x=0)", "1"], ["diff(Y, x).subs(x=0)", "0"]]},
     X + "FINAL_ANSWER = cos(x)", X + "FINAL_ANSWER = sin(x)"),
]


@pytest.mark.sagecell
@pytest.mark.parametrize("name, spec, good, bad", PROTOTYPE_CASES, ids=[c[0] for c in PROTOTYPE_CASES])
def test_prototype_types(run, name, spec, good, bad):
    g = verify(good, spec, run)
    b = verify(bad, spec, run)
    assert g.verdict in ("math_verified", "numerically_verified"), g.to_dict()
    assert b.verdict == "math_incorrect", b.to_dict()


INEQ_CASES = [
    ("correct", "RealSet.unbounded_below_open(-1)", "math_verified"),
    ("closed_at_boundary", "RealSet.unbounded_below_closed(-1)", "math_incorrect"),
    ("case2_bound_only", "RealSet.unbounded_below_open(-12/5)", "math_incorrect"),
    ("case2_not_intersected", "RealSet.unbounded_below_open(-1) + RealSet.open(3/4, 1)", "math_incorrect"),
    ("near_miss", "RealSet.unbounded_below_open(-10001/10000)", "math_incorrect"),
    ("empty", "RealSet()", "math_incorrect"),
    ("all_reals", "RealSet.real_line()", "math_incorrect"),
    ("not_a_realset", "[-1]", "format_error"),
]


@pytest.mark.sagecell
@pytest.mark.parametrize("name, answer, verdict", INEQ_CASES, ids=[c[0] for c in INEQ_CASES])
def test_inequality_solution(run, name, answer, verdict):
    r = verify(X + f"FINAL_ANSWER = {answer}", INEQ, run)
    assert r.verdict == verdict, r.to_dict()


@pytest.mark.sagecell
def test_inequality_with_irrational_critical_points(run):
    spec = {"type": "inequality_solution", "vars": ["x"], "var": "x", "inequality": "x^2 - 2 < 0"}
    assert verify(X + "FINAL_ANSWER = RealSet.open(-sqrt(2), sqrt(2))", spec, run).verdict == "math_verified"
    assert verify(X + "FINAL_ANSWER = RealSet.closed(-sqrt(2), sqrt(2))", spec, run).verdict == "math_incorrect"


@pytest.mark.sagecell
def test_inequality_with_pole(run):
    spec = {"type": "inequality_solution", "vars": ["x"], "var": "x", "inequality": "1/(x-1) > 0"}
    assert verify(X + "FINAL_ANSWER = RealSet.unbounded_above_open(1)", spec, run).verdict == "math_verified"
    assert verify(X + "FINAL_ANSWER = RealSet.unbounded_above_closed(1)", spec, run).verdict == "math_incorrect"


@pytest.mark.sagecell
def test_trig_inequality_is_unverifiable(run):
    spec = {"type": "inequality_solution", "vars": ["x"], "var": "x", "inequality": "sin(x) > 0"}
    assert verify(X + "FINAL_ANSWER = RealSet.open(0, pi)", spec, run).verdict == "unverifiable"


@pytest.mark.sagecell
def test_notebook_that_raises(run):
    r = verify(X + "1/0", INEQ, run)
    assert r.verdict == "execution_error"
    assert "ZeroDivisionError" in r.error


@pytest.mark.sagecell
def test_notebook_with_syntax_error(run):
    assert verify("def f(:\n    pass", INEQ, run).verdict == "execution_error"


@pytest.mark.sagecell
def test_missing_final_answer(run):
    assert verify(X + "y = 1", INEQ, run).verdict == "format_error"


@pytest.mark.sagecell
def test_same_input_same_report(run):
    spec = PROTOTYPE_CASES[0][1]
    a = verify(PROTOTYPE_CASES[0][2], spec, run).to_dict()
    b = verify(PROTOTYPE_CASES[0][2], spec, run).to_dict()
    assert a == b
