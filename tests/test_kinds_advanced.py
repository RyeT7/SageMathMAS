import re

import pytest

from conftest import make_claim
from verifier import verify

X = "x = var('x')\n"
OK = ("verified",)
BAD = ("incorrect",)
SOFT = ("verified", "unverifiable")
FMT = ("format_error",)  # unreadable
SHAPE = ("unverifiable",)  # readable, but not what the claim asks for


def op(objective, sense="min", constraints=(), vars=("x",)):
    return make_claim("optimum", {"objective": objective, "sense": sense, "constraints": list(constraints)}, vars=vars)


def fa(value, points):
    return f"FINAL_ANSWER = {{'value': {value}, 'points': [{points}]}}"


OPTIMUM = [
    ("quadratic_min", op("x^2-4*x+5"), fa(1, "2"), OK),
    ("max_on_interval", op("x*(1-x)", "max", ["x >= 0", "x <= 1"]), fa("1/4", "1/2"), OK),
    ("open_domain", op("x+1/x", constraints=["x > 0"]), fa(2, "1"), OK),
    ("endpoint_minimum", op("x^3-3*x", constraints=["x >= -3", "x <= 3"]), fa(-18, "-3"), OK),
    ("unbounded_below", op("x^3"), fa("-oo", ""), OK),
    ("infimum_not_attained", op("1/x", constraints=["x > 0"]), fa(0, ""), OK),
    ("point_as_relation", op("x^2", constraints=["x >= 1"]), X + fa(1, "x == 1"), OK),
    ("lagrange_convex", op("x^2+y^2", constraints=["x+y == 2"], vars=("x", "y")), fa(2, "(1, 1)"), OK),
    ("unbounded_two_vars", op("x^2-y", vars=("x", "y")), fa("-oo", ""), OK),
    ("transcendental", op("exp(x)-2*x"), fa("2-2*log(2)", "log(2)"), SOFT),
    ("nonconvex_two_vars", op("x*y", "max", ["x+y == 2"], vars=("x", "y")), fa(1, "(1, 1)"), SOFT),
    ("constant_on_interval", op("abs(x-1)+abs(x+2)"), fa(3, "0"), SOFT),
    ("wrong_value", op("x^2-4*x+5"), fa(2, "2"), BAD),
    ("local_not_global", op("x^3-3*x", constraints=["x >= -3", "x <= 3"]), fa(-2, "1"), BAD),
    ("missing_minimizer", op("x^4-2*x^2"), fa(-1, "1"), BAD),
    ("wrong_point", op("x*(1-x)", "max", ["x >= 0", "x <= 1"]), fa("1/4", "1/3"), BAD),
    ("infeasible_point", op("x^2", constraints=["x >= 1"]), fa(0, "0"), BAD),
    ("lagrange_wrong", op("x^2+y^2", constraints=["x+y == 2"], vars=("x", "y")), fa(4, "(2, 0)"), BAD),
    ("nonconvex_wrong", op("x*y", "max", ["x+y == 2"], vars=("x", "y")), fa("3/4", "(1/2, 3/2)"), BAD),
    ("transcendental_wrong", op("exp(x)-2*x"), fa(1, "0"), BAD),
    ("format_list", op("x^2"), "FINAL_ANSWER = [0, 0]", SHAPE),
    ("format_symbolic_value", op("x^2"), X + "FINAL_ANSWER = {'value': x, 'points': [0]}", SHAPE),
    ("format_infinite_with_points", op("x^3"), fa("-oo", "0"), SHAPE),
]


def ineq(statement, region=(), vars=("x",)):
    return make_claim("inequality", {"statement": statement, "region": list(region)}, vars=vars)


XY = "x, y = var('x y')\n"
BOX2 = ["x >= -2", "x <= 2", "y >= -1", "y <= 1"]

INEQUALITY = [
    ("perfect_square", ineq("x^2-2*x+1 >= 0"), "FINAL_ANSWER = True", OK),
    ("am_gm_on_region", ineq("x + 1/x >= 2", ["x > 0"]), "FINAL_ANSWER = True", OK),
    ("strict_fails_at_zero", ineq("x^2 > 0"), "FINAL_ANSWER = False", OK),
    ("counterexample_certificate", ineq("x^2 > 0"), "FINAL_ANSWER = False\nCERTIFICATE = 0", OK),
    ("sos_certificate", ineq("x^2+y^2 >= 2*x*y", vars=("x", "y")), XY + "FINAL_ANSWER = True\nCERTIFICATE = [(1, x - y)]", OK),
    ("interval_proof_1d", ineq("sin(x) <= 1", ["x >= 0", "x <= 10"]), "FINAL_ANSWER = True", OK),
    ("interval_proof_2d", ineq("exp(x) + y^2 > x", BOX2, vars=("x", "y")), "FINAL_ANSWER = True", OK),
    ("wrong_false", ineq("x^2-2*x+1 >= 0"), "FINAL_ANSWER = False", BAD),
    ("wrong_true_at_zero", ineq("x^2 > 0"), "FINAL_ANSWER = True", BAD),
    ("wrong_true_2d", ineq("x^2+y^2 >= 3*x*y", vars=("x", "y")), "FINAL_ANSWER = True", BAD),
    ("wrong_true_transcendental", ineq("exp(x) >= 2*x+1"), "FINAL_ANSWER = True", BAD),
    ("bad_certificate", ineq("x^2+y^2 >= 2*x*y", vars=("x", "y")), XY + "FINAL_ANSWER = True\nCERTIFICATE = [(1, x + y)]", ("unverifiable",)),
    ("format_relation", ineq("x^2 >= 0"), X + "FINAL_ANSWER = x^2 >= 0", SHAPE),
    ("format_string", ineq("x^2 >= 0"), "FINAL_ANSWER = 'True'", FMT),
]


def wi(prop, **objects):
    vars = ("x",) if prop == "ode_solution" else ()
    return make_claim("witness", {"property": prop, **objects}, vars=vars)


def ode(eqn, ics=None):
    objects = {"ode": eqn, "function": "y", "var": "x"}
    if ics:
        objects["ics"] = [{"order": o, "at": a, "value": v} for o, a, v in ics]
    return wi("ode_solution", **objects)


def ode_param(eqn, ics=None):
    objects = {"property": "ode_solution", "ode": eqn, "function": "y", "var": "x"}
    if ics:
        objects["ics"] = [{"order": o, "at": a, "value": v} for o, a, v in ics]
    return make_claim("witness", objects, vars=("x", "k"), assumptions=("k > 0",))


DRAG = "diff(y(x), x) + (k/5)*y(x) == -9.8"
KX = "x, k = var('x k')\n"


DIAG = [[2, 0], [0, 3]]
SYM = [[2, 1], [1, 2]]
RANK1 = [[1, 2, 3], [2, 4, 6], [3, 6, 9]]
OSC = "diff(y(x), x, 2) + y(x) == 0"
OSC_ICS = [(0, "0", "1"), (1, "0", "0")]

WITNESS = [
    ("eigen_diagonal", wi("eigenpair", matrix=DIAG), "FINAL_ANSWER = [(2, [vector([1, 0])]), (3, [vector([0, 1])])]", OK),
    ("eigen_sage_output", wi("eigenpair", matrix=SYM), "FINAL_ANSWER = matrix(QQ, [[2,1],[1,2]]).eigenvectors_right()", OK),
    ("eigen_none_real", wi("eigenpair", matrix=[[0, -1], [1, 0]]), "FINAL_ANSWER = []", OK),
    ("eigen_float", wi("eigenpair", matrix=SYM), "FINAL_ANSWER = matrix(RDF, [[2,1],[1,2]]).eigenvectors_right()", SOFT),
    ("kernel", wi("kernel_basis", matrix=RANK1), "FINAL_ANSWER = matrix(QQ, [[1,2,3],[2,4,6],[3,6,9]]).right_kernel().basis()", OK),
    ("inverse", wi("inverse", matrix=[[1, 2], [3, 4]]), "FINAL_ANSWER = matrix(QQ, [[1,2],[3,4]]).inverse()", OK),
    ("inverse_singular_none", wi("inverse", matrix=[[1, 2], [2, 4]]), "FINAL_ANSWER = None", OK),
    ("linear_free_parameter", wi("linear_solution", matrix=[[1, 1], [2, 2]], rhs=[1, 2]), "t = var('t')\nFINAL_ANSWER = vector([1 - t, t])", OK),
    ("linear_unique", wi("linear_solution", matrix=[[1, 1], [1, -1]], rhs=[3, 1]), "FINAL_ANSWER = vector([2, 1])", OK),
    ("linear_inconsistent_none", wi("linear_solution", matrix=[[1, 1], [1, 1]], rhs=[1, 2]), "FINAL_ANSWER = None", OK),
    ("span_basis", wi("basis_of_span", vectors=[[1, 0, 1], [2, 0, 2], [0, 1, 0]]), "FINAL_ANSWER = [vector([1,0,1]), vector([0,1,0])]", OK),
    ("ode_general_desolve", ode(OSC), X + "y = function('y')(x)\nFINAL_ANSWER = desolve(diff(y, x, 2) + y == 0, y)", OK),
    ("ode_initial_conditions", ode(OSC, OSC_ICS), X + "FINAL_ANSWER = cos(x)", OK),
    ("ode_first_order", ode("x*diff(y(x), x) - 2*y(x) == x^3"), "x, c = var('x c')\nFINAL_ANSWER = x^3 + c*x^2", OK),
    ("ode_relation_answer", ode("diff(y(x), x) == y(x)"), "x, C = var('x C')\ny = function('y')\nFINAL_ANSWER = y(x) == C*exp(x)", OK),
    ("ode_parameter_with_ics", ode_param(DRAG, [(0, "0", "77")]), KX + "FINAL_ANSWER = (77 + 49/k)*exp(-k*x/5) - 49/k", OK),
    ("ode_parameter_general", ode_param("diff(y(x), x) == k*y(x)"), "x, k, C = var('x k C')\nFINAL_ANSWER = C*exp(k*x)", OK),
    ("eigen_missing_value", wi("eigenpair", matrix=DIAG), "FINAL_ANSWER = [(2, [vector([1, 0])])]", BAD),
    ("eigen_wrong_vector", wi("eigenpair", matrix=SYM), "FINAL_ANSWER = [(3, [vector([1, -1])]), (1, [vector([1, -1])])]", BAD),
    ("kernel_too_small", wi("kernel_basis", matrix=RANK1), "FINAL_ANSWER = [vector([2, -1, 0])]", BAD),
    ("kernel_left_instead_of_right", wi("kernel_basis", matrix=[[1, 1], [0, 0]]), "FINAL_ANSWER = matrix(QQ, [[1,1],[0,0]]).kernel().basis()", BAD),
    ("inverse_wrong", wi("inverse", matrix=[[1, 2], [3, 4]]), "FINAL_ANSWER = matrix([[4,-2],[-3,1]])", BAD),
    ("linear_particular_only", wi("linear_solution", matrix=[[1, 1], [2, 2]], rhs=[1, 2]), "FINAL_ANSWER = vector([1, 0])", BAD),
    ("span_dependent", wi("basis_of_span", vectors=[[1, 0, 1], [2, 0, 2], [0, 1, 0]]), "FINAL_ANSWER = [vector([1,0,1]), vector([2,0,2])]", BAD),
    ("ode_missing_constant", ode(OSC), X + "FINAL_ANSWER = cos(x)", BAD),
    ("ode_wrong_initial_condition", ode(OSC, OSC_ICS), X + "FINAL_ANSWER = sin(x)", BAD),
    ("ode_wrong_sign", ode("diff(y(x), x) == 2*y(x)"), "x, C = var('x C')\nFINAL_ANSWER = C*exp(-2*x)", BAD),
    ("ode_parameter_wrong_constant", ode_param(DRAG, [(0, "0", "77")]), KX + "FINAL_ANSWER = (77 + 48/k)*exp(-k*x/5) - 48/k", BAD),
    ("ode_parameter_wrong_ic", ode_param(DRAG, [(0, "0", "77")]), KX + "FINAL_ANSWER = (70 + 49/k)*exp(-k*x/5) - 49/k", BAD),
    ("ode_parameter_particular_for_general", ode_param("diff(y(x), x) == k*y(x)"), KX + "FINAL_ANSWER = exp(k*x)", BAD),
    ("format_ode_piecewise", ode_param(DRAG, [(0, "0", "77")]), KX + "FINAL_ANSWER = piecewise([([0, 0], -49/5*x + 77), ((0, oo), (77 + 49/k)*exp(-k*x/5) - 49/k)], var=x)", SHAPE),
    ("format_inverse_list_of_numbers", wi("inverse", matrix=[[1, 2], [3, 4]]), "FINAL_ANSWER = [1, 2]", SHAPE),
    ("format_kernel_wrong_length", wi("kernel_basis", matrix=RANK1), "FINAL_ANSWER = [vector([1, 2])]", SHAPE),
    ("format_ode_string", ode(OSC), "FINAL_ANSWER = 'cos(x)'", FMT),
]


def de(type_, target, domain="real", vars=("x",)):
    if not isinstance(target, str):
        vars = ()
    return make_claim("decomposition", {"type": type_, "target": target}, vars=vars, domain=domain)


DECOMPOSITION = [
    ("factor_over_qq", de("factorization", "x^4-1", "rational"), X + "FINAL_ANSWER = factor(x^4-1)", OK),
    ("factor_over_reals", de("factorization", "x^2-2"), X + "FINAL_ANSWER = (x-sqrt(2))*(x+sqrt(2))", OK),
    ("factor_polynomial_ring", de("factorization", "2*x^2-2", "rational"), "R.<x> = QQ[]\nFINAL_ANSWER = (2*x^2-2).factor()", OK),
    ("factor_two_variables", de("factorization", "x^2-y^2", "rational", ("x", "y")), "x, y = var('x y')\nFINAL_ANSWER = (x-y)*(x+y)", OK),
    ("partial_fractions", de("partial_fractions", "1/(x^2-1)", "rational"), X + "FINAL_ANSWER = (1/(x^2-1)).partial_fraction()", OK),
    ("partial_fractions_polynomial_part", de("partial_fractions", "(x^3+1)/(x^2-4)", "rational"), X + "FINAL_ANSWER = ((x^3+1)/(x^2-4)).partial_fraction()", OK),
    ("lu_with_pivoting", de("LU", [[0, 1], [2, 3]]), "FINAL_ANSWER = matrix(QQ, [[0,1],[2,3]]).LU()", OK),
    ("qr_over_aa", de("QR", [[3, 1], [4, 2]]), "FINAL_ANSWER = matrix(AA, [[3,1],[4,2]]).QR()", OK),
    ("svd_numeric", de("SVD", [[3, 0], [4, 5]]), "U, S, V = matrix(RDF, [[3,0],[4,5]]).SVD()\nFINAL_ANSWER = (U, S, V)", SOFT),
    ("diagonalization_sage_order", de("diagonalization", [[2, 1], [1, 2]]), "FINAL_ANSWER = matrix(QQ, [[2,1],[1,2]]).diagonalization()", OK),
    ("not_diagonalizable_none", de("diagonalization", [[1, 1], [0, 1]]), "FINAL_ANSWER = None", OK),
    ("factor_not_complete", de("factorization", "x^4-1", "rational"), X + "FINAL_ANSWER = (x^2-1)*(x^2+1)", BAD),
    ("factor_wrong_product", de("factorization", "x^4-1", "rational"), X + "FINAL_ANSWER = (x-1)*(x+1)*(x^2-1)", BAD),
    ("partial_fractions_wrong_coefficient", de("partial_fractions", "1/(x^2-1)", "rational"), X + "FINAL_ANSWER = 1/(x-1) - 1/(x+1)", BAD),
    ("partial_fractions_not_split", de("partial_fractions", "1/(x^2-1)", "rational"), X + "FINAL_ANSWER = 1/(x^2-1)", BAD),
    ("lu_not_triangular", de("LU", [[1, 2], [3, 4]]), "FINAL_ANSWER = (matrix([[1,2],[3,4]]), identity_matrix(2))", BAD),
    ("diagonalization_wrong", de("diagonalization", [[2, 1], [1, 2]]), "FINAL_ANSWER = (matrix([[1,1],[1,-1]]), diagonal_matrix([1, 3]))", BAD),
    ("diagonalizable_answered_none", de("diagonalization", [[2, 1], [1, 2]]), "FINAL_ANSWER = None", BAD),
    ("svd_numeric_wrong", de("SVD", [[3, 0], [4, 5]]), "U, S, V = matrix(RDF, [[3,0],[4,6]]).SVD()\nFINAL_ANSWER = (U, S, V)", ("unverifiable", "incorrect")),
    ("format_lu_single_matrix", de("LU", [[1, 2], [3, 4]]), "FINAL_ANSWER = matrix([[1,2],[3,4]])", SHAPE),
    ("format_factor_list", de("factorization", "x^2-1", "rational"), X + "FINAL_ANSWER = [x-1, x+1]", SHAPE),
]


def _ids(cases):
    return [c[0] for c in cases]


def _explain(v):
    return "\n".join(f"T{e.tier} {e.checker} {e.property} {e.verdict} {'C' if e.certain else 'U'} {e.detail}"
                     for e in v.evidence) + f"\np_correct={v.p_correct}"


def _check(sage, claim, code, expected):
    v = verify(claim, code, runner=sage)
    assert v.status in expected, _explain(v)
    if v.status == "incorrect":
        assert v.revision_instruction
    if v.status == "format_error":
        assert "FINAL_ANSWER" in v.revision_instruction
    return v


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code, expected", OPTIMUM, ids=_ids(OPTIMUM))
def test_optimum(sage, name, claim, code, expected):
    _check(sage, claim, code, expected)


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code, expected", INEQUALITY, ids=_ids(INEQUALITY))
def test_inequality(sage, name, claim, code, expected):
    _check(sage, claim, code, expected)


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code, expected", WITNESS, ids=_ids(WITNESS))
def test_witness(sage, name, claim, code, expected):
    _check(sage, claim, code, expected)


@pytest.mark.sagecell
@pytest.mark.parametrize("name, claim, code, expected", DECOMPOSITION, ids=_ids(DECOMPOSITION))
def test_decomposition(sage, name, claim, code, expected):
    _check(sage, claim, code, expected)


@pytest.mark.sagecell
def test_unbounded_inequality_without_certificate_is_unverifiable(sage):
    _check(sage, ineq("x^2+y^2 >= 2*x*y", vars=("x", "y")), "FINAL_ANSWER = True", ("unverifiable",))


@pytest.mark.sagecell
def test_optimum_message_does_not_reveal_the_optimum(sage):
    v = _check(sage, op("x^2-4*x+5"), fa(2, "2"), BAD)
    detail = v.revision_instruction.split("fails.")[1].split(" This was")[0]
    assert not re.search(r"value (about )?1(?![\d/.])", detail), v.revision_instruction
    assert "x = 2" not in detail, v.revision_instruction
    v = _check(sage, op("x*y", "max", ["x+y == 2"], vars=("x", "y")), fa("3/4", "(1/2, 3/2)"), BAD)
    assert "(1, 1)" not in v.revision_instruction
