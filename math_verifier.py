from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from typing import Callable

MARK = "__CHECK__"
FAIL_MARK = "__NOTEBOOK_ERROR__"

SUPPORTED_TYPES = frozenset({
    "inequality_solution", "solve_equation", "indefinite_integral", "definite_integral",
    "derivative", "limit", "eigen", "linear_system", "matrix_inverse", "diagonalization", "ode",
})
FORMAT_CHECKS = frozenset({"final_answer_present", "final_answer_is_realset"})
PASSING_VERDICTS = frozenset({"math_verified", "numerically_verified", "partially_verified", "unverifiable"})

FORMAT_CONTRACT = {
    "inequality_solution": ("a Sage RealSet built from the bounds computed in earlier cells, e.g. "
                            "RealSet.open(a, b), RealSet.closed(a, b), RealSet.unbounded_below_open(a), "
                            "RealSet.unbounded_above_closed(a); join pieces with + for a union; "
                            "RealSet() for the empty set"),
    "solve_equation": "a list of solution values, e.g. [2, 3] (plain values, not x == 2)",
    "indefinite_integral": "a symbolic expression F(x) (constant optional)",
    "definite_integral": "a number or exact expression",
    "derivative": "a symbolic expression",
    "limit": "a number, exact expression, or +Infinity",
    "eigen": "the output of A.eigenvectors_right()",
    "linear_system": "the solution vector (vector or list)",
    "matrix_inverse": "a matrix",
    "diagonalization": "a tuple (D, P) with A == P*D*P^-1",
    "ode": "a symbolic expression for y(x)",
}

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def spec_hash(spec: dict) -> str:
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


SAGE_PRELUDE = r'''
import random as _rnd
_rnd.seed(int(_SEED))
def _report(name, ok, detail="", exact=True):
    status = "SKIP" if ok is None else ("PASS" if ok else "FAIL")
    print("__CHECK__|%s|%s|%s|%s" % (name, status, "E" if exact else "N", str(detail).replace("\n", " ")[:300]))

def _parse(s, names):
    loc = {n: SR.var(n) for n in names}
    loc.update({"pi": pi, "e": e, "I": I, "oo": oo, "Infinity": Infinity})
    return sage_eval(str(s), locals=loc)

def _is_zero(expr, names, trials=25, tol=1e-8):
    expr = SR(expr)
    try:
        if bool(expr.simplify_full() == 0):
            return True, "exact"
    except Exception:
        pass
    syms = [SR.var(n) for n in names]
    bad = 0
    tested = 0
    for _ in range(trials):
        pt = {s: _rnd.uniform(0.3, 2.7) for s in syms}
        try:
            val = complex(expr.subs(pt).n())
        except Exception:
            continue
        tested += 1
        if abs(val) > tol * max(1.0, abs(val)):
            bad += 1
    if tested == 0:
        return None, "could not evaluate"
    return bad == 0, "numeric %d/%d points ok" % (tested - bad, tested)

def _close(a, b, tol=1e-8):
    try:
        if bool(SR(a) == SR(b)):
            return True, True
    except Exception:
        pass
    try:
        ok = abs(complex(SR(a).n()) - complex(SR(b).n())) <= tol * max(1.0, abs(complex(SR(b).n())))
        return ok, False
    except Exception:
        return False, False

def _as_values(sols, var):
    out = []
    for s in sols:
        if hasattr(s, "rhs") and hasattr(s, "lhs") and s.operator() is not None and "==" in str(s):
            out.append(s.rhs())
        else:
            out.append(s)
    return out

def _find_abs(ex, acc):
    _o = ex.operator()
    if _o is not None and getattr(_o, "__name__", str(_o)) == "abs":
        acc.append((ex, ex.operands()[0]))
    for o in ex.operands():
        _find_abs(o, acc)
    return acc

def _real_roots(ex, v, max_degree=12):
    ex = SR(ex)
    out = []
    for part in (ex.numerator(), ex.denominator()):
        p = part.polynomial(AA)
        if p.degree() > max_degree:
            raise ValueError("degree %d too high" % p.degree())
        if p != 0:
            out += p.roots(AA, multiplicities=False)
    return out

def _show(p):
    try:
        return str(p.radical_expression())
    except Exception:
        return str(p)

def _ineq_truth(rel, v, p):
    import operator as _op
    try:
        d = AA((rel.lhs() - rel.rhs()).subs({v: SR(p)}))
    except Exception:
        return False
    f = rel.operator()
    if f is _op.gt: return d > 0
    if f is _op.ge: return d >= 0
    if f is _op.lt: return d < 0
    if f is _op.le: return d <= 0
    if f is _op.eq: return d == 0
    if f is _op.ne: return d != 0
    raise ValueError("unsupported relation %s" % f)
'''


def _wrap(name: str, body: str) -> str:
    indented = "\n".join("    " + line for line in body.strip("\n").splitlines())
    return f"try:\n{indented}\nexcept Exception as _ex:\n    _report({name!r}, None, 'check crashed: %r' % (_ex,))\n"


def _names(spec: dict) -> list[str]:
    return spec.get("vars") or ([spec["var"]] if "var" in spec else ["x"])


def checks_for(spec: dict) -> str:
    t = spec.get("type")
    n = _names(spec)
    v = spec.get("var", n[0])
    s = json.dumps(spec)
    head = f"_spec = {s}\n_names = {n!r}\n_v = SR.var({v!r})\n"

    if t == "inequality_solution":
        body = head + """
if not isinstance(FINAL_ANSWER, RealSet):
    _report('final_answer_is_realset', False, 'FINAL_ANSWER must be a RealSet, got %s' % type(FINAL_ANSWER).__name__)
else:
    _report('final_answer_is_realset', True)
    _rel = _parse(_spec['inequality'], _names)
    _f = _rel.lhs() - _rel.rhs()
    _absterms = []
    for _ab, _a in _find_abs(_f, []):
        if not any(bool((_ab - _b) == 0) for _b, _ in _absterms):
            _absterms.append((_ab, _a))
    if len(_names) != 1 or len(_absterms) > 4:
        _report('membership_matches_inequality', None, 'unsupported: needs one variable and at most 4 abs() terms')
    else:
        try:
            _crit = []
            for _ab, _a in _absterms:
                _crit += _real_roots(_a, _v)
            for _k in range(2 ** len(_absterms)):
                _sub = {_ab: (_a if (_k >> _i) & 1 else -_a) for _i, (_ab, _a) in enumerate(_absterms)}
                _crit += _real_roots(_f.subs(_sub), _v)
            for _k in range(FINAL_ANSWER.n_components()):
                _iv = FINAL_ANSWER.get_interval(_k)
                for _end in (_iv.lower(), _iv.upper()):
                    if _end not in (-Infinity, +Infinity):
                        _crit.append(AA(_end))
            _crit = sorted(set(_crit))
            if _crit:
                _pts = [_crit[0] - 1] + [_c for _c in _crit] + [(_a + _b) / 2 for _a, _b in zip(_crit, _crit[1:])] + [_crit[-1] + 1]
            else:
                _pts = [AA(0)]
            _bad = None
            for _p in sorted(_pts):
                _t = bool(_ineq_truth(_rel, _v, _p))
                _m = bool(FINAL_ANSWER.contains(_p))
                if _t != _m:
                    _bad = (_p, _t, _m)
                    break
            if _bad is None:
                _report('membership_matches_inequality', True, 'exact, %d test points' % len(_pts))
            else:
                _p, _t, _m = _bad
                _report('membership_matches_inequality', False,
                        '%s = %s: the inequality is %s but FINAL_ANSWER %s it' %
                        (_v, _show(_p), _t, 'contains' if _m else 'does not contain'))
        except Exception as _ex:
            _report('membership_matches_inequality', None, 'unsupported expression: %s' % (_ex,))
"""
    elif t == "indefinite_integral":
        body = head + """
_f = _parse(_spec['integrand'], _names)
_ok, _how = _is_zero(diff(SR(FINAL_ANSWER), _v) - _f, _names)
_report('antiderivative_differentiates_back', _ok, _how, _how == 'exact')
"""
    elif t == "derivative":
        body = head + """
_f = _parse(_spec['function'], _names)
_ref = diff(_f, _v, int(_spec.get('order', 1)))
_ok, _how = _is_zero(SR(FINAL_ANSWER) - _ref, _names)
_report('matches_independent_diff', _ok, _how, _how == 'exact')
"""
    elif t == "definite_integral":
        body = head + """
_f = _parse(_spec['integrand'], _names)
_a = _parse(_spec['lower'], _names); _b = _parse(_spec['upper'], _names)
_num, _err = numerical_integral(_f, _a, _b)
_ok, _ex = _close(FINAL_ANSWER, _num, tol=1e-6)
_report('matches_numerical_quadrature', _ok,
        'FINAL_ANSWER=%s quadrature=%s' % (SR(FINAL_ANSWER).n(digits=10), _num), False)
"""
    elif t == "limit":
        body = head + """
_f = _parse(_spec['function'], _names)
_p = _parse(_spec['point'], _names)
_ref = _f.limit(**{str(_v): _p})
_ok, _ex = _close(FINAL_ANSWER, _ref)
_report('matches_independent_limit', _ok, 'FINAL_ANSWER=%s ref=%s' % (FINAL_ANSWER, _ref), _ex)
"""
    elif t == "solve_equation":
        body = head + """
_eq = _parse(_spec['equation'], _names)
_vals = _as_values(list(FINAL_ANSWER), _v)
_res = _eq.lhs() - _eq.rhs()
_all = True
_exact = True
for _r in _vals:
    _ok, _how = _is_zero(_res.subs({_v: _r}), _names)
    _all = _all and bool(_ok)
    _exact = _exact and _how == 'exact'
_report('every_root_satisfies_equation', _all, '%d roots tested' % len(_vals), _exact)
_ref = [s.rhs() for s in solve(_eq, _v)]
_missing = []
_exact = True
for _r in _ref:
    _hits = [_close(_r, _q) for _q in _vals]
    if not any(_h[0] for _h in _hits):
        _missing.append(_r)
    elif not any(_h[0] and _h[1] for _h in _hits):
        _exact = False
_report('no_roots_missing', len(_missing) == 0, 'missing=%s' % _missing, _exact)
"""
    elif t == "eigen":
        body = f"_A = matrix(QQbar, {spec['matrix']!r})\n" + """
_n = _A.nrows()
_lams = []
_ok_vecs = True
for _lam, _vecs, _mult in FINAL_ANSWER:
    _lams += [QQbar(_lam)] * int(_mult)
    for _vv in _vecs:
        _vv = vector(QQbar, _vv)
        if _vv.is_zero() or (_A * _vv - QQbar(_lam) * _vv) != 0:
            _ok_vecs = False
_report('Av_equals_lambda_v', _ok_vecs)
_ref = sorted(sum([[r] * m for r, m in _A.charpoly().roots(QQbar)], []),
              key=lambda z: (z.real(), z.imag()))
_got = sorted(_lams, key=lambda z: (z.real(), z.imag()))
_report('eigenvalues_match_charpoly', _ref == _got, 'got=%s ref=%s' % (_got, _ref))
"""
    elif t == "linear_system":
        body = f"_A = matrix(QQbar, {spec['A']!r}); _b = vector(QQbar, {spec['b']!r})\n" + """
_report('A_x_equals_b', _A * vector(QQbar, list(FINAL_ANSWER)) == _b)
"""
    elif t == "matrix_inverse":
        body = f"_A = matrix(QQbar, {spec['matrix']!r})\n" + """
_report('A_times_inverse_is_identity', _A * matrix(QQbar, FINAL_ANSWER) == identity_matrix(QQbar, _A.nrows()))
"""
    elif t == "diagonalization":
        body = f"_A = matrix(QQbar, {spec['matrix']!r})\n" + """
_D, _P = FINAL_ANSWER
_D = matrix(QQbar, _D); _P = matrix(QQbar, _P)
_report('D_is_diagonal', _D.is_diagonal())
_report('P_invertible', _P.det() != 0)
_report('A_equals_P_D_Pinv', _P.det() != 0 and _P * _D * _P.inverse() == _A)
"""
    elif t == "ode":
        body = head + """
Y = SR(FINAL_ANSWER)
_loc = {k: SR.var(k) for k in _names}; _loc['Y'] = Y
_ok, _how = _is_zero(sage_eval(_spec['residual'], locals=_loc), _names)
_report('solution_satisfies_ode', _ok, _how, _how == 'exact')
for _i, (_lhs, _rhs) in enumerate(_spec.get('ics', [])):
    _l = sage_eval(_lhs, locals=_loc); _r = _parse(_rhs, _names)
    _ok, _ex = _close(_l, _r)
    _report('initial_condition_%d' % _i, _ok, '%s vs %s' % (_l, _r), _ex)
"""
    else:
        return f"_report('unsupported_type', None, {str(t)!r})\n"
    return _wrap(str(t), body)


def ground_truth_check(spec: dict, expected: str) -> str:
    n = _names(spec)
    v = spec.get("var", n[0])
    body = f"_names = {n!r}\n_v = SR.var({v!r})\n_exp = _parse({expected!r}, _names)\n"
    if spec["type"] == "indefinite_integral":
        body += "_ok, _how = _is_zero(diff(SR(FINAL_ANSWER) - _exp, _v), _names)\n"
    elif spec["type"] == "inequality_solution":
        body += "_ok = isinstance(FINAL_ANSWER, RealSet) and FINAL_ANSWER == RealSet(_exp); _how = 'exact'\n"
    elif spec["type"] == "solve_equation":
        body += ("_g = _as_values(list(FINAL_ANSWER), _v)\n"
                 "_ok = all(any(_close(a, b)[0] for b in _g) for a in _exp) and len(_g) == len(_exp)\n_how = ''\n")
    elif spec["type"] in ("derivative", "ode"):
        body += "_ok, _how = _is_zero(SR(FINAL_ANSWER) - _exp, _names)\n"
    else:
        body += "_ok = _close(FINAL_ANSWER, _exp)[0]; _how = ''\n"
    body += "_report('matches_ground_truth', _ok, _how)\n"
    return _wrap("ground_truth", body)


Runner = Callable[[str], tuple[str, str]]

_LOCAL_DRIVER = r'''
import sys
from sage.all__sagemath_symbolics import *
try:
    from sage.all import *
except Exception:
    pass
from sage.repl.preparse import preparse_file
src = open(sys.argv[1], encoding="utf-8").read()
exec(compile(preparse_file(src), "<notebook>", "exec"), globals())
'''


def local_runner(timeout: int = 120, python: str = sys.executable) -> Runner:
    def run(code: str) -> tuple[str, str]:
        with tempfile.TemporaryDirectory() as d:
            src, drv = os.path.join(d, "nb.sage"), os.path.join(d, "driver.py")
            with open(src, "w", encoding="utf-8") as f:
                f.write(code)
            with open(drv, "w", encoding="utf-8") as f:
                f.write(_LOCAL_DRIVER)
            try:
                p = subprocess.run([python, drv, src], capture_output=True, text=True,
                                   encoding="utf-8", timeout=timeout)
                return p.stdout, p.stderr
            except subprocess.TimeoutExpired:
                return "", "TIMEOUT"
    return run


def sagecell_runner(timeout: int = 90) -> Runner:
    from sagecell_client import run_sagecell

    def run(code: str) -> tuple[str, str]:
        try:
            return run_sagecell(code, timeout=timeout)
        except Exception as e:
            return "", f"SAGECELL_UNREACHABLE: {e}"
    return run


def get_runner(kind: str | None = None) -> Runner:
    kind = (kind or os.environ.get("VERIFIER_RUNNER", "sagecell")).strip().lower()
    if kind == "sagecell":
        return sagecell_runner()
    if kind == "local":
        return local_runner(python=os.environ.get("VERIFIER_SAGE_PYTHON", sys.executable))
    raise ValueError(f"Unknown VERIFIER_RUNNER {kind!r}; use 'sagecell' or 'local'")


@dataclass
class CheckResult:
    name: str
    passed: bool | None
    detail: str = ""
    exact: bool = True


@dataclass
class VerificationReport:
    executed: bool
    checks: list[CheckResult] = field(default_factory=list)
    error: str = ""
    tampered: bool = False

    @property
    def verdict(self) -> str:
        if self.tampered:
            return "spec_tampered"
        if not self.executed and self.error.startswith("SAGECELL_UNREACHABLE"):
            return "verifier_unavailable"
        if not self.executed:
            return "execution_error"
        if any(c.passed is False for c in self.checks if c.name in FORMAT_CHECKS):
            return "format_error"
        if any(c.passed is False for c in self.checks):
            return "math_incorrect"
        math = [c for c in self.checks if c.name not in FORMAT_CHECKS]
        decided = [c for c in math if c.passed is not None]
        if not decided:
            return "unverifiable"
        if len(decided) < len(math):
            return "partially_verified"
        return "math_verified" if all(c.exact for c in decided) else "numerically_verified"

    def revision_instruction(self) -> str:
        v = self.verdict
        if v == "execution_error":
            return ("The notebook code failed while running: " + (self.error or "unknown error")[:500]
                    + ". Fix the code so every cell runs.")
        failed = [c for c in self.checks if c.passed is False]
        details = "; ".join(f"{c.name} ({c.detail})" for c in failed)
        if v == "format_error":
            return ("The notebook does not define FINAL_ANSWER in the required form: " + details
                    + ". The last code cell must assign FINAL_ANSWER as specified.")
        return ("The notebook runs but its result is mathematically wrong. Failed checks: "
                + details
                + ". Fix the computation so FINAL_ANSWER is correct; do not change the narrative.")

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, **asdict(self)}


def notebook_code(ipynb_path: str) -> str:
    with open(ipynb_path, encoding="utf-8") as f:
        nb = json.load(f)
    return "\n\n".join("".join(c["source"]) if isinstance(c["source"], list) else c["source"]
                       for c in nb["cells"] if c.get("cell_type") == "code")


def build_script(code: str, spec: dict, expected: str | None = None) -> str:
    seed = int(spec_hash(spec)[:15], 16)
    checks = checks_for(spec) + (ground_truth_check(spec, expected) if expected else "")
    return (
        "from sage.repl.preparse import preparse as _preparse\n"
        f"_SEED = {seed}\n"
        "_nb_ok = True\n"
        "try:\n"
        f"    exec(_preparse({code or 'pass'!r}), globals())\n"
        "except BaseException as _nb_ex:\n"
        "    _nb_ok = False\n"
        f"    print('{FAIL_MARK}|%s: %s' % (type(_nb_ex).__name__, str(_nb_ex).replace(chr(10), ' ')))\n"
        + SAGE_PRELUDE
        + "if _nb_ok and 'FINAL_ANSWER' not in globals():\n"
          "    _report('final_answer_present', False, 'FINAL_ANSWER not defined')\n"
          "elif _nb_ok:\n"
          "    _report('final_answer_present', True)\n"
        + "\n".join("    " + line for line in checks.splitlines()) + "\n"
    )


def parse_output(out: str, err: str) -> VerificationReport:
    out = _ANSI.sub("", out or "")
    err = _ANSI.sub("", err or "")
    for line in out.splitlines():
        if line.startswith(FAIL_MARK + "|"):
            return VerificationReport(False, error=line.split("|", 1)[1].strip())
    checks = []
    for line in out.splitlines():
        if line.startswith(MARK + "|"):
            _, name, status, exact, detail = (line.split("|", 4) + ["", ""])[:5]
            checks.append(CheckResult(name, None if status == "SKIP" else status == "PASS", detail, exact != "N"))
    if not checks:
        return VerificationReport(False, error=(err or "no output")[-1000:])
    return VerificationReport(True, checks)


def verify(code: str, spec: dict, runner: Runner, expected: str | None = None,
           expected_hash: str | None = None) -> VerificationReport:
    if expected_hash is not None and spec_hash(spec) != expected_hash:
        return VerificationReport(False, error="verification_spec does not match its recorded hash", tampered=True)
    out, err = runner(build_script(code, spec, expected))
    return parse_output(out, err)


if __name__ == "__main__":
    run = get_runner()
    good = "x = var('x')\nf = x*sin(x)\nFINAL_ANSWER = integrate(f, x)"
    bad = "x = var('x')\nf = x*sin(x)\nFINAL_ANSWER = x*cos(x) + sin(x)"
    spec = {"type": "indefinite_integral", "vars": ["x"], "integrand": "x*sin(x)"}
    for label, code in [("good", good), ("bad", bad)]:
        r = verify(code, spec, run, expected="sin(x) - x*cos(x)")
        print(label, r.verdict, [(c.name, c.passed) for c in r.checks])
