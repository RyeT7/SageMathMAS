import re

import pytest

from conftest import make_claim
from verifier import verify

X = "x = var('x')\n"
K = "k = var('k')\n"
XY = "x, y = var('x y')\n"


def eq(op, expr, var="x", vars=("x",), assumptions=(), **params):
    return make_claim("equality", {"lhs_op": op, "expr": expr, "var": var, **params}, vars=vars, assumptions=assumptions)


def ss(equations, unknowns=("x",), domain="real", assumptions=()):
    return make_claim("solution_set", {"equations": list(equations), "unknowns": list(unknowns)}, vars=(), domain=domain,
                      assumptions=assumptions)


def iq(*inequalities):
    return make_claim("inequality_solution", {"inequalities": list(inequalities), "var": "x"})


EQUALITY_CORRECT = [
    ("antiderivative_trig", eq("integrate", "x*sin(x)"), X + "FINAL_ANSWER = integrate(x*sin(x), x)"),
    ("antiderivative_with_constant", eq("integrate", "2*x + 1"), X + "FINAL_ANSWER = x^2 + x + 7"),
    ("antiderivative_arctan", eq("integrate", "1/(x^2 + 1)"), X + "FINAL_ANSWER = arctan(x)"),
    ("derivative_product", eq("diff", "x^2*exp(x)"), X + "FINAL_ANSWER = (x^2 + 2*x)*exp(x)"),
    ("second_derivative", eq("diff", "sin(x)^2", order=2), X + "FINAL_ANSWER = 2*cos(2*x)"),
    ("limit_sinc", eq("limit", "sin(x)/x", point="0"), X + "FINAL_ANSWER = limit(sin(x)/x, x=0)"),
    ("limit_removable", eq("limit", "(x^2 - 1)/(x - 1)", point="1"), X + "FINAL_ANSWER = 2"),
    ("limit_at_infinity", eq("limit", "(3*x^2 + 1)/(x^2 - 5)", point="oo"), X + "FINAL_ANSWER = 3"),
    ("limit_one_sided_pole", eq("limit", "(x + 1)/x", point="0", dir="+"), X + "FINAL_ANSWER = +Infinity"),
    ("gaussian_integral", eq("definite_integral", "exp(-x^2)", lower="0", upper="oo"), X + "FINAL_ANSWER = sqrt(pi)/2"),
    ("polynomial_integral", eq("definite_integral", "x^2", lower="0", upper="3"), X + "FINAL_ANSWER = 9"),
    ("basel_sum", eq("sum", "1/k^2", var="k", vars=("k",), lower="1", upper="oo"), K + "FINAL_ANSWER = pi^2/6"),
    ("finite_sum", eq("sum", "k", var="k", vars=("k",), lower="1", upper="100"), K + "FINAL_ANSWER = 5050"),
    ("integral_up_to_its_variable", eq("definite_integral", "3*exp(3*x)", lower="0", upper="x"), X + "FINAL_ANSWER = exp(3*x) - 1"),
    ("integral_with_abs_up_to_its_variable", eq("definite_integral", "sqrt(19)*exp(3*x)", lower="0", upper="x", assumptions=("x > 0",)), X + "FINAL_ANSWER = 1/3*sqrt(19)*abs(e^(3*x) - 1)"),
    ("integral_with_symbolic_bound", eq("definite_integral", "x^2", vars=("x", "y"), lower="0", upper="y"), XY + "FINAL_ANSWER = y^3/3"),
    ("sum_up_to_its_variable", eq("sum", "k", var="k", vars=("k",), lower="1", upper="k"), K + "FINAL_ANSWER = k*(k + 1)/2"),
    ("simplify_rational", eq("simplify", "(x^2 - 1)/(x - 1)"), X + "FINAL_ANSWER = x + 1"),
    ("simplify_trig_identity", eq("simplify", "sin(2*x)"), X + "FINAL_ANSWER = 2*sin(x)*cos(x)"),
    ("evaluate_constant", eq("evaluate", "sin(pi/6) + sqrt(8)", var=None, vars=()), "FINAL_ANSWER = 1/2 + 2*sqrt(2)"),
    ("simplify_under_assumption", eq("simplify", "sqrt(x^2)", assumptions=("x > 0",)), X + "FINAL_ANSWER = x"),
]

EQUALITY_WRONG = [
    ("antiderivative_sign", eq("integrate", "x*sin(x)"), X + "FINAL_ANSWER = x*cos(x)"),
    ("antiderivative_dropped_term", eq("integrate", "2*x + 1"), X + "FINAL_ANSWER = x^2"),
    ("derivative_missing_product_rule", eq("diff", "x*sin(x)"), X + "FINAL_ANSWER = x*cos(x)"),
    ("limit_sinc_zero", eq("limit", "sin(x)/x", point="0"), X + "FINAL_ANSWER = 0"),
    ("limit_removable_wrong", eq("limit", "(x^2 - 1)/(x - 1)", point="1"), X + "FINAL_ANSWER = 1"),
    ("limit_pole_wrong_sign", eq("limit", "(x + 1)/x", point="0", dir="+"), X + "FINAL_ANSWER = -Infinity"),
    ("integral_decimal_guess", eq("definite_integral", "exp(-x^2)", lower="0", upper="1"), X + "FINAL_ANSWER = 0.8"),
    ("basel_double", eq("sum", "1/k^2", var="k", vars=("k",), lower="1", upper="oo"), K + "FINAL_ANSWER = pi^2/3"),
    ("finite_sum_off_by_one", eq("sum", "k", var="k", vars=("k",), lower="1", upper="100"), K + "FINAL_ANSWER = 4950"),
    ("integral_up_to_its_variable_wrong", eq("definite_integral", "3*exp(3*x)", lower="0", upper="x"), X + "FINAL_ANSWER = exp(3*x)"),
    ("integral_with_symbolic_bound_wrong", eq("definite_integral", "x^2", vars=("x", "y"), lower="0", upper="y"), XY + "FINAL_ANSWER = y^3/2"),
    ("sum_up_to_its_variable_wrong", eq("sum", "k", var="k", vars=("k",), lower="1", upper="k"), K + "FINAL_ANSWER = k^2/2"),
    ("sqrt_without_assumption", eq("simplify", "sqrt(x^2)"), X + "FINAL_ANSWER = x"),
    ("evaluate_wrong_trig", eq("evaluate", "sin(pi/6)", var=None, vars=()), "FINAL_ANSWER = sqrt(3)/2"),
]

SOLUTION_CORRECT = [
    ("quadratic", ss(["x^2 - 5*x + 6 == 0"]), X + "FINAL_ANSWER = [2, 3]"),
    ("solve_output_format", ss(["x^2 - 4 == 0"]), X + "FINAL_ANSWER = solve(x^2 - 4 == 0, x)"),
    ("no_real_roots", ss(["x^2 + 1 == 0"]), X + "FINAL_ANSWER = []"),
    ("complex_roots", ss(["x^2 + 1 == 0"], domain="complex"), X + "FINAL_ANSWER = [I, -I]"),
    ("cubic_real_root", ss(["x^3 - 2 == 0"]), X + "FINAL_ANSWER = [2^(1/3)]"),
    ("excluded_pole", ss(["(x^2 - 1)/(x - 1) == 0"]), X + "FINAL_ANSWER = [-1]"),
    ("linear_system", ss(["x + y == 3", "x - y == 1"], ("x", "y")), XY + "FINAL_ANSWER = [(2, 1)]"),
    # a flat list of one value per unknown can only mean one solution
    ("linear_system_flat", ss(["x + y == 3", "x - y == 1"], ("x", "y")), XY + "FINAL_ANSWER = [2, 1]"),
    ("independent_rates_flat", ss(["16 == 2*pi*x", "16 == 20*pi*y"], ("x", "y")), XY + "FINAL_ANSWER = [8/pi, 4/5/pi]"),
    ("circle_line", ss(["x^2 + y^2 == 1", "x == y"], ("x", "y")), XY + "FINAL_ANSWER = [(sqrt(2)/2, sqrt(2)/2), (-sqrt(2)/2, -sqrt(2)/2)]"),
    ("transcendental", ss(["exp(x) == 2"]), X + "FINAL_ANSWER = [log(2)]"),
    ("integer_domain", ss(["(2*x - 1)*(x - 3) == 0"], domain="integer"), X + "FINAL_ANSWER = [3]"),
    ("assumption_excludes_root", ss(["x^2 - 4 == 0"], assumptions=("x > 0",)), X + "FINAL_ANSWER = [2]"),
    # Mean Value Theorem point on [1, 7] for x^(-7): the root -c lies outside the interval
    ("mvt_point_in_interval", ss(["-7*c^(-8) == (7^(-7) - 1^(-7))/(7 - 1)"], ("c",), assumptions=("1 < c", "c < 7")),
     "c = var('c')\nFINAL_ANSWER = [7*(1/137257)^(1/8)]"),
]

SOLUTION_WRONG = [
    ("wrong_root", ss(["x^2 - 5*x + 6 == 0"]), X + "FINAL_ANSWER = [2, 4]"),
    ("linear_system_flat_wrong", ss(["x + y == 3", "x - y == 1"], ("x", "y")), XY + "FINAL_ANSWER = [1, 2]"),
    ("missing_root", ss(["x^3 - x == 0"]), X + "FINAL_ANSWER = [0, 1]"),
    ("complex_root_in_real_domain", ss(["x^2 + 1 == 0"]), X + "FINAL_ANSWER = [I]"),
    ("incomplete_complex", ss(["x^2 + 1 == 0"], domain="complex"), X + "FINAL_ANSWER = [I]"),
    ("pole_included", ss(["(x^2 - 1)/(x - 1) == 0"]), X + "FINAL_ANSWER = [-1, 1]"),
    ("system_swapped", ss(["x + y == 3", "x - y == 1"], ("x", "y")), XY + "FINAL_ANSWER = [(1, 2)]"),
    ("transcendental_wrong", ss(["exp(x) == 2"]), X + "FINAL_ANSWER = [log(3)]"),
    ("non_integer_in_integer_domain", ss(["(2*x - 1)*(x - 3) == 0"], domain="integer"), X + "FINAL_ANSWER = [3, 1/2]"),
    ("missing_root_allowed_by_assumptions", ss(["x^3 - x == 0"], assumptions=("x >= 0",)), X + "FINAL_ANSWER = [1]"),
]

ABS = "abs((3-4*x)/7) > 3+2*x"

INEQUALITY_CORRECT = [
    ("abs_linear", iq(ABS), X + "FINAL_ANSWER = RealSet.unbounded_below_open(-1)"),
    ("quadratic_open", iq("x^2 - 4 < 0"), X + "FINAL_ANSWER = RealSet.open(-2, 2)"),
    ("rational_with_pole", iq("(x-1)/(x+2) >= 0"),
     X + "FINAL_ANSWER = RealSet.unbounded_below_open(-2) + RealSet.unbounded_above_closed(1)"),
    ("abs_closed", iq("abs(x-1) <= 2"), X + "FINAL_ANSWER = RealSet.closed(-1, 3)"),
    ("always_true", iq("x^2 + 1 > 0"), X + "FINAL_ANSWER = RealSet.real_line()"),
    ("never_true", iq("x^2 < 0"), X + "FINAL_ANSWER = RealSet()"),
    ("conjunction", iq("x > 0", "x^2 < 9"), X + "FINAL_ANSWER = RealSet.open(0, 3)"),
    ("built_from_computed_bounds", iq(ABS), X + "a = (3 - 21) / (14 + 4)\nFINAL_ANSWER = RealSet.unbounded_below_open(a)"),
]

INEQUALITY_WRONG = [
    ("abs_closed_endpoint", iq(ABS), X + "FINAL_ANSWER = RealSet.unbounded_below_closed(-1)"),
    ("abs_other_branch", iq(ABS), X + "FINAL_ANSWER = RealSet.unbounded_below_open(-12/5)"),
    ("abs_empty", iq(ABS), X + "FINAL_ANSWER = RealSet()"),
    ("abs_everything", iq(ABS), X + "FINAL_ANSWER = RealSet.real_line()"),
    ("pole_included", iq("(x-1)/(x+2) >= 0"),
     X + "FINAL_ANSWER = RealSet.unbounded_below_closed(-2) + RealSet.unbounded_above_closed(1)"),
    ("strict_made_closed", iq("x^2 - 4 < 0"), X + "FINAL_ANSWER = RealSet.closed(-2, 2)"),
    ("transcendental_wrong_endpoint", iq("exp(x) > 2"), X + "FINAL_ANSWER = RealSet.unbounded_above_open(log(3))"),
]


def _ids(cases):
    return [c[0] for c in cases]


def _explain(v):
    return "\n".join(f"T{e.tier} {e.checker} {e.property} {e.verdict} {'C' if e.certain else 'U'} {e.detail}"
                     for e in v.evidence) + f"\np_correct={v.p_correct}"


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code", EQUALITY_CORRECT, ids=_ids(EQUALITY_CORRECT))
def test_equality_correct(sage, name, claim, code):
    v = verify(claim, code, runner=sage)
    assert v.status == "verified", _explain(v)


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code", EQUALITY_WRONG, ids=_ids(EQUALITY_WRONG))
def test_equality_wrong(sage, name, claim, code):
    v = verify(claim, code, runner=sage)
    assert v.status == "incorrect", _explain(v)
    assert v.revision_instruction


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code", SOLUTION_CORRECT, ids=_ids(SOLUTION_CORRECT))
def test_solution_set_correct(sage, name, claim, code):
    v = verify(claim, code, runner=sage)
    assert v.status == "verified", _explain(v)


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code", SOLUTION_WRONG, ids=_ids(SOLUTION_WRONG))
def test_solution_set_wrong(sage, name, claim, code):
    v = verify(claim, code, runner=sage)
    assert v.status == "incorrect", _explain(v)
    assert v.revision_instruction


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code", INEQUALITY_CORRECT, ids=_ids(INEQUALITY_CORRECT))
def test_inequality_correct(sage, name, claim, code):
    v = verify(claim, code, runner=sage)
    assert v.status == "verified", _explain(v)


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code", INEQUALITY_WRONG, ids=_ids(INEQUALITY_WRONG))
def test_inequality_wrong(sage, name, claim, code):
    v = verify(claim, code, runner=sage)
    assert v.status == "incorrect", _explain(v)
    assert v.revision_instruction


@pytest.mark.sagecell
def test_transcendental_inequality_is_not_rejected(sage):
    v = verify(iq("exp(x) > 2"), X + "FINAL_ANSWER = RealSet.unbounded_above_open(log(2))", runner=sage)
    assert v.status in ("verified", "unverifiable"), _explain(v)


@pytest.mark.sagecell
def test_missing_interval_message_does_not_reveal_the_endpoint(sage):
    v = verify(iq(ABS), X + "FINAL_ANSWER = RealSet()", runner=sage)
    assert v.status == "incorrect"
    assert not re.search(r"(?<![\d/.])-1(?![\d/.])", v.revision_instruction), v.revision_instruction


@pytest.mark.sagecell
def test_missing_root_message_does_not_reveal_it(sage):
    v = verify(ss(["x^3 - x == 0"]), X + "FINAL_ANSWER = [0, 1]", runner=sage)
    assert v.status == "incorrect"
    assert "-1" not in v.revision_instruction


@pytest.mark.sagecell
@pytest.mark.parametrize("claim, code", [
    (eq("limit", "sin(x)/x", point="0"), X + "FINAL_ANSWER = 'one'"),
    (iq(ABS), X + "FINAL_ANSWER = '(-oo, -1)'"),
], ids=["eq_string", "iq_string"])
def test_unreadable_final_answer_is_format_error(sage, claim, code):
    v = verify(claim, code, runner=sage)
    assert v.status == "format_error", _explain(v)
    assert "FINAL_ANSWER" in v.revision_instruction


@pytest.mark.sagecell
@pytest.mark.parametrize("claim, code, status", [
    (eq("integrate", "x"), X + "FINAL_ANSWER = [x^2/2]", "verified"),
    (eq("integrate", "x"), X + "y = var('y')\nFINAL_ANSWER = (y == x^2/2)", "verified"),
    (eq("integrate", "x"), X + "y = var('y')\nFINAL_ANSWER = (y == x^2/3)", "incorrect"),
    (eq("integrate", "x"), X + "FINAL_ANSWER = [x^2/3]", "incorrect"),
], ids=["one_item_list", "named", "named_wrong", "one_item_list_wrong"])
def test_same_answer_in_another_form_is_still_checked(sage, claim, code, status):
    v = verify(claim, code, runner=sage)
    assert v.status == status, _explain(v)


@pytest.mark.sagecell
@pytest.mark.parametrize("claim, code", [
    (eq("integrate", "x"), X + "FINAL_ANSWER = (x == x^2/2)"),
    (ss(["x^2 - 4 == 0"]), X + "FINAL_ANSWER = 2"),
    (ss(["x + y == 3", "x - y == 1"], ("x", "y")), XY + "FINAL_ANSWER = [2]"),
    (ss(["x + y == 3", "x - y == 1"], ("x", "y")), XY + "FINAL_ANSWER = [(2,), (1,)]"),
    (ss(["x^2 - 4 == 0"]), X + "y = var('y')\nFINAL_ANSWER = [y]"),
    (iq(ABS), X + "FINAL_ANSWER = [-1]"),
    (iq(ABS), X + "FINAL_ANSWER = (-oo, -1)"),
    (iq(ABS), X + "FINAL_ANSWER = x < -1"),
], ids=["eq_relation", "ss_scalar", "ss_wrong_arity", "ss_one_tuples", "ss_free_symbol",
        "iq_list", "iq_tuple", "iq_relation"])
def test_answer_in_another_shape_is_unverifiable(sage, claim, code):
    v = verify(claim, code, runner=sage)
    assert v.status == "unverifiable", _explain(v)
    assert [e.checker for e in v.evidence] == ["shape"]
