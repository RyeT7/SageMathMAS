from __future__ import annotations

FORMAT_FN = "_wi_prepare"

_PROPS = {
    "eigenpair": ("eigenpairs", "eigenspaces"),
    "kernel_basis": ("in_kernel", "kernel_dimension"),
    "inverse": ("inverse",),
    "linear_solution": ("solves", "solution_family"),
    "basis_of_span": ("in_span", "spans"),
}

_FORMATS = {
    "eigenpair": ("a list of (eigenvalue, eigenvectors) pairs, e.g. [(2, [vector([1, 0])]), (3, [vector([0, 1])])], "
                  "with every eigenvalue in the domain and a basis of each eigenspace; the output of "
                  "A.eigenvectors_right() is accepted"),
    "kernel_basis": "a list of vectors forming a basis of the null space {v : A*v = 0}, e.g. A.right_kernel().basis(); [] if it is trivial",
    "inverse": "the inverse matrix, or None if the matrix is singular",
    "linear_solution": ("the solution vector of A*x = b; for infinitely many solutions use free parameter symbols, "
                        "e.g. t = var('t'); vector([1 - t, t]); None if the system has no solution"),
    "basis_of_span": "a list of linearly independent vectors that span the same space as the given vectors",
    "ode_solution": ("the solution y as an expression in the variable (y(x) == expr is also accepted); without initial "
                     "conditions it must be the general solution with arbitrary constants such as _C, c1, c2"),
}

PROPERTY_TEXT = {
    "eigenpairs": "every listed pair satisfies A*v = lambda*v with v nonzero and lambda in the domain",
    "eigenspaces": "every eigenvalue of A in the domain is listed, each with a basis of its eigenspace",
    "in_kernel": "every listed vector satisfies A*v = 0 and the vectors are linearly independent",
    "kernel_dimension": "the number of vectors equals the dimension of the null space of A",
    "inverse": "FINAL_ANSWER*A = A*FINAL_ANSWER = I, or FINAL_ANSWER is None and A is singular",
    "solves": "A*x = b holds for every value of the free parameters, or FINAL_ANSWER is None and the system is inconsistent",
    "solution_family": "the free parameters describe the whole solution set",
    "in_span": "every listed vector lies in the span of the given vectors and the listed vectors are linearly independent",
    "spans": "the number of listed vectors equals the dimension of the span",
    "satisfies": "FINAL_ANSWER satisfies the differential equation",
    "initial_conditions": "FINAL_ANSWER satisfies the initial conditions",
    "general": "FINAL_ANSWER has as many independent arbitrary constants as the order of the differential equation",
}


def required(claim: dict) -> tuple[str, ...]:
    objects = claim.get("objects") or {}
    prop = objects.get("property")
    if prop == "ode_solution":
        return ("satisfies", "initial_conditions") if objects.get("ics") else ("satisfies", "general")
    return _PROPS.get(prop, ())


def answer_format(objects: dict) -> str:
    return _FORMATS.get((objects or {}).get("property"), "")


def tier_entries(claim: dict, tier: int) -> list[tuple[str, str, float | None]]:
    props = required(claim)
    ode = (claim.get("objects") or {}).get("property") == "ode_solution"
    tiers = (0, 1, 3, 4) if ode else (0, 4)
    if tier not in tiers:
        return []
    return [(p, f"_wi_t{tier}_{p}", None) for p in props]


SAGE = r'''
from sage.symbolic.operators import FDerivativeOperator as _FDeriv
_WI = {}

def _wi_exact():
    if _WI['inexact']:
        raise _NA('FINAL_ANSWER has floating-point entries; only the numeric check applies')

def _wi_numeric_only():
    if not _WI['inexact']:
        raise _NA('the exact check settles exact answers')

def _wi_field():
    return {'real': AA, 'complex': QQbar, 'rational': QQ, 'integer': QQ}[_DOMAIN]

def _wi_in_domain(z):
    z = QQbar(z)
    if _DOMAIN == 'complex':
        return True
    if z.imag() != 0:
        return False
    if _DOMAIN in ('rational', 'integer'):
        return AA(z).minpoly().degree() == 1
    return True

def _wi_q(M, what):
    try:
        return M.change_ring(QQbar)
    except Exception:
        raise _NA('%s is not made of algebraic numbers' % what)

def _wi_vec_list(raw, n, what):
    if raw is None or isinstance(raw, (str, bytes, dict)):
        raise _FormatError('%s must be a list of vectors, got %s' % (what, type(raw).__name__))
    if hasattr(raw, 'basis') and callable(raw.basis) and not isinstance(raw, (list, tuple)):
        raw = list(raw.basis())
    if isinstance(raw, (_Vector, _MatrixEl)) or not isinstance(raw, (list, tuple)):
        raise _FormatError('%s must be a list of vectors, got %s' % (what, type(raw).__name__))
    return [_answer_vector(t, '%s[%d]' % (what, i), n) for i, t in enumerate(raw)]

def _wi_fmt_vec(v):
    return '(%s)' % ', '.join(str(t) for t in v)

def _wi_cnum_vec(v):
    return vector(CDF, [complex(_cnum(t)) for t in v])

def _wi_rel(x, ref):
    return float(x) / max(1.0, float(ref))

def _wi_prepare():
    prop = _O.get('property')
    _WI['prop'] = prop
    _WI['inexact'] = _inexact(FINAL_ANSWER)
    if prop == 'ode_solution':
        _wi_prep_ode()
        return
    if prop not in ('eigenpair', 'kernel_basis', 'inverse', 'linear_solution', 'basis_of_span'):
        raise _ClaimError('unknown witness property %r' % prop)
    if prop == 'basis_of_span':
        V = _claim_matrix(_O.get('vectors'), 'objects.vectors')
        _WI['V'] = V
        _WI['vecs'] = _wi_vec_list(FINAL_ANSWER, V.ncols(), 'FINAL_ANSWER')
        return
    A = _claim_matrix(_O.get('matrix'))
    _WI['A'] = A
    n = A.ncols()
    raw = FINAL_ANSWER
    if prop in ('eigenpair', 'inverse') and not A.is_square():
        raise _ClaimError('objects.matrix must be square for %s' % prop)
    if prop == 'eigenpair':
        if isinstance(raw, dict):
            items = list(raw.items())
        elif isinstance(raw, (list, tuple)):
            items = list(raw)
        else:
            raise _FormatError('FINAL_ANSWER must be a list of (eigenvalue, eigenvectors) pairs, got %s' % type(raw).__name__)
        pairs = []
        for i, it in enumerate(items):
            if not isinstance(it, (list, tuple)) or len(it) not in (2, 3):
                raise _FormatError('FINAL_ANSWER[%d] must be a pair (eigenvalue, eigenvectors), got %s' % (i, it))
            lam, vs = it[0], it[1]
            if isinstance(lam, (str, bytes, list, tuple, dict)) or (isinstance(lam, _Expr) and lam.is_relational()):
                raise _FormatError('the eigenvalue in FINAL_ANSWER[%d] must be a number' % i)
            if isinstance(vs, (list, tuple)) and vs and all(isinstance(t, (list, tuple, _Vector, _MatrixEl)) for t in vs):
                vecs = [_answer_vector(t, 'an eigenvector in FINAL_ANSWER[%d]' % i, n) for t in vs]
            else:
                vecs = [_answer_vector(vs, 'the eigenvector in FINAL_ANSWER[%d]' % i, n)]
            lam = SR(lam)
            if lam.variables():
                raise _FormatError('the eigenvalue %s is not a number' % lam)
            pairs.append((lam, vecs))
        _WI['pairs'] = pairs
    elif prop == 'kernel_basis':
        _WI['vecs'] = _wi_vec_list(raw, n, 'FINAL_ANSWER')
    elif prop == 'inverse':
        _WI['B'] = None if raw is None else _answer_matrix(raw, 'FINAL_ANSWER', (n, n))
    else:
        b = _claim_vector(_O.get('rhs'))
        if len(b) != A.nrows():
            raise _ClaimError('objects.rhs has %d entries but the matrix has %d rows' % (len(b), A.nrows()))
        _WI['b'] = b
        if raw is None:
            _WI['x'] = None
        else:
            x = _answer_vector(raw, 'FINAL_ANSWER', n)
            _WI['x'] = x
            _WI['params'] = sorted(set(v for t in x for v in SR(t).variables()), key=str)

def _wi_t0_eigenpairs():
    _wi_exact()
    A = _wi_q(_WI['A'], 'objects.matrix')
    for lam, vecs in _WI['pairs']:
        try:
            l = _qqbar(lam)
        except Exception:
            raise _NA('the eigenvalue %s is not an algebraic number' % lam)
        if not _wi_in_domain(l):
            _ev('eigenpairs', 'fail', True, 'the eigenvalue %s is not in the %s domain' % (lam, _DOMAIN))
            return
        for v in vecs:
            vq = _wi_q(matrix(v).transpose(), 'an eigenvector').column(0)
            if vq == 0:
                _ev('eigenpairs', 'fail', True, 'the zero vector is listed as an eigenvector for %s' % lam)
                return
            if A * vq != l * vq:
                _ev('eigenpairs', 'fail', True, 'the pair (%s, %s) does not satisfy A*v = lambda*v' % (lam, _wi_fmt_vec(v)))
                return
    _ev('eigenpairs', 'pass', True, 'every listed pair satisfies A*v = lambda*v exactly')

def _wi_eigen_groups():
    groups = []
    for lam, vecs in _WI['pairs']:
        l = _qqbar(lam)
        for g in groups:
            if g[0] == l:
                g[1].extend(vecs)
                break
        else:
            groups.append([l, list(vecs)])
    return groups

def _wi_t0_eigenspaces():
    _wi_exact()
    A = _wi_q(_WI['A'], 'objects.matrix')
    n = A.nrows()
    evs = [e for e in A.charpoly().roots(QQbar, multiplicities=False) if _wi_in_domain(e)]
    try:
        groups = _wi_eigen_groups()
    except Exception:
        raise _NA('a listed eigenvalue is not an algebraic number')
    listed = [g[0] for g in groups]
    missing = [e for e in evs if e not in listed]
    if missing:
        _ev('eigenspaces', 'fail', True, 'FINAL_ANSWER lists %d of the %d distinct eigenvalues of A in the %s domain' % (len(evs) - len(missing), len(evs), _DOMAIN))
        return
    for l, vecs in groups:
        if l not in evs:
            continue
        M = _wi_q(matrix([list(v) for v in vecs]), 'the eigenvectors')
        r = M.rank()
        geo = n - (A - l * identity_matrix(QQbar, n)).rank()
        if r < len(vecs):
            _ev('eigenspaces', 'fail', True, 'the vectors listed for the eigenvalue %s are linearly dependent' % _show(l))
            return
        if r != geo:
            _ev('eigenspaces', 'fail', True, 'for the eigenvalue %s the listed vectors span a space of dimension %d, but the eigenspace has dimension %d' % (_show(l), r, geo))
            return
    _ev('eigenspaces', 'pass', True, 'all %d eigenvalues are listed with a basis of each eigenspace (exact)' % len(evs))

def _wi_t4_eigenpairs():
    _wi_numeric_only()
    A = _WI['A'].change_ring(CDF)
    na = max(1.0, float(A.norm()))
    for lam, vecs in _WI['pairs']:
        l = complex(_cnum(lam))
        if _DOMAIN != 'complex' and abs(l.imag) > 1e-9 * max(1, abs(l)):
            _ev('eigenpairs', 'fail', False, 'the eigenvalue %s is not real' % lam)
            return
        for v in vecs:
            w = _wi_cnum_vec(v)
            if w.norm() < 1e-12:
                _ev('eigenpairs', 'fail', False, 'the zero vector is listed as an eigenvector for %s' % lam)
                return
            if (A * w - l * w).norm() > 1e-9 * na * w.norm():
                _ev('eigenpairs', 'fail', False, 'the pair (%s, %s) does not satisfy A*v = lambda*v numerically' % (lam, _wi_fmt_vec(v)))
                return
    _ev('eigenpairs', 'pass', False, 'every listed pair satisfies A*v = lambda*v to 1e-9 relative accuracy')

def _wi_t4_eigenspaces():
    _wi_numeric_only()
    A = _wi_q(_WI['A'], 'objects.matrix')
    n = A.nrows()
    evs = [e for e in A.charpoly().roots(QQbar, multiplicities=False) if _wi_in_domain(e)]
    for e in evs:
        geo = n - (A - e * identity_matrix(QQbar, n)).rank()
        vecs = [v for lam, vs in _WI['pairs'] if abs(complex(_cnum(lam)) - complex(e)) <= 1e-8 * max(1, abs(complex(e))) for v in vs]
        if not vecs:
            _ev('eigenspaces', 'fail', False, 'FINAL_ANSWER does not list every eigenvalue of A in the %s domain' % _DOMAIN)
            return
        M = matrix(CDF, [list(_wi_cnum_vec(v)) for v in vecs])
        sv = M.singular_values()
        r = sum(1 for s in sv if s > 1e-9 * max(1, sv[0]))
        if r != len(vecs) or r != geo:
            _ev('eigenspaces', 'fail', False, 'for an eigenvalue near %s the listed vectors do not form a basis of its eigenspace (numeric rank %d, dimension %d)' % (_short(e), r, geo))
            return
    _ev('eigenspaces', 'pass', False, 'every eigenvalue is listed with the right number of independent eigenvectors (numeric)')

def _wi_rank_list(vecs):
    return _wi_q(matrix([list(v) for v in vecs]), 'the listed vectors').rank() if vecs else 0

def _wi_t0_in_kernel():
    _wi_exact()
    A = _wi_q(_WI['A'], 'objects.matrix')
    for v in _WI['vecs']:
        vq = _wi_q(matrix(v).transpose(), 'a listed vector').column(0)
        if vq == 0:
            _ev('in_kernel', 'fail', True, 'the zero vector is listed')
            return
        if A * vq != 0:
            _ev('in_kernel', 'fail', True, 'A*v is not 0 for v = %s' % _wi_fmt_vec(v))
            return
    if _wi_rank_list(_WI['vecs']) < len(_WI['vecs']):
        _ev('in_kernel', 'fail', True, 'the listed vectors are linearly dependent')
        return
    _ev('in_kernel', 'pass', True, 'every listed vector is in the null space and they are independent (exact)')

def _wi_t0_kernel_dimension():
    A = _wi_q(_WI['A'], 'objects.matrix')
    null = A.ncols() - A.rank()
    k = len(_WI['vecs'])
    if k != null:
        _ev('kernel_dimension', 'fail', True, 'FINAL_ANSWER lists %d vector(s), but the null space has dimension %d' % (k, null))
    else:
        _ev('kernel_dimension', 'pass', True, 'the number of vectors equals the nullity %d (exact rank)' % null)

def _wi_numeric_rank(vecs):
    if not vecs:
        return 0
    M = matrix(CDF, [list(_wi_cnum_vec(v)) for v in vecs])
    sv = M.singular_values()
    return sum(1 for s in sv if s > 1e-9 * max(1, sv[0]))

def _wi_t4_in_kernel():
    _wi_numeric_only()
    A = _WI['A'].change_ring(CDF)
    na = max(1.0, float(A.norm()))
    for v in _WI['vecs']:
        w = _wi_cnum_vec(v)
        if w.norm() < 1e-12 or (A * w).norm() > 1e-9 * na * w.norm():
            _ev('in_kernel', 'fail', False, 'A*v is not 0 numerically for v = %s' % _wi_fmt_vec(v))
            return
    if _wi_numeric_rank(_WI['vecs']) < len(_WI['vecs']):
        _ev('in_kernel', 'fail', False, 'the listed vectors are numerically dependent')
        return
    _ev('in_kernel', 'pass', False, 'every listed vector is in the null space to 1e-9 relative accuracy')

def _wi_t4_kernel_dimension():
    raise _NA('the exact check settles the dimension')

def _wi_t0_inverse():
    A = _wi_q(_WI['A'], 'objects.matrix')
    n = A.nrows()
    B = _WI['B']
    if B is None:
        if A.det() == 0:
            _ev('inverse', 'pass', True, 'A is singular and FINAL_ANSWER is None')
        else:
            _ev('inverse', 'fail', True, 'FINAL_ANSWER is None, but A is invertible (det A is not 0)')
        return
    if A.det() == 0:
        _ev('inverse', 'fail', True, 'A is singular, so it has no inverse')
        return
    _wi_exact()
    Bq = _wi_q(B, 'FINAL_ANSWER')
    I = identity_matrix(QQbar, n)
    if A * Bq != I or Bq * A != I:
        _ev('inverse', 'fail', True, 'A*FINAL_ANSWER is not the identity matrix')
        return
    _ev('inverse', 'pass', True, 'A*FINAL_ANSWER = FINAL_ANSWER*A = I exactly')

def _wi_t4_inverse():
    _wi_numeric_only()
    if _WI['B'] is None:
        raise _NA('settled exactly')
    A = _WI['A'].change_ring(CDF)
    B = _WI['B'].change_ring(CDF)
    n = A.nrows()
    err = max((A * B - identity_matrix(CDF, n)).norm(), (B * A - identity_matrix(CDF, n)).norm())
    if err > 1e-9 * max(1.0, float(A.norm()) * float(B.norm())):
        _ev('inverse', 'fail', False, 'A*FINAL_ANSWER differs from I by %s' % _short(err))
    else:
        _ev('inverse', 'pass', False, 'A*FINAL_ANSWER = I to 1e-9 relative accuracy')

def _wi_consistent():
    A = _wi_q(_WI['A'], 'objects.matrix')
    b = _wi_q(matrix(_WI['b']).transpose(), 'objects.rhs')
    return A.rank() == A.augment(b).rank(), A

def _wi_t0_solves():
    ok, A = _wi_consistent()
    x = _WI['x']
    if x is None:
        if ok:
            _ev('solves', 'fail', True, 'FINAL_ANSWER is None, but the system has a solution')
        else:
            _ev('solves', 'pass', True, 'the system is inconsistent and FINAL_ANSWER is None')
        return
    if not ok:
        _ev('solves', 'fail', True, 'the system has no solution, so FINAL_ANSWER cannot satisfy it')
        return
    _wi_exact()
    res = _WI['A'].change_ring(SR) * vector(SR, list(x)) - vector(SR, list(_WI['b']))
    for i, r in enumerate(res):
        if not _exact_zero(r):
            _ev('solves', 'fail', True, 'row %d of A*x = b does not hold for FINAL_ANSWER' % (i + 1))
            return
    _ev('solves', 'pass', True, 'A*x = b holds identically in the free parameters (exact)' if _WI['params'] else 'A*x = b holds exactly')

def _wi_t0_solution_family():
    ok, A = _wi_consistent()
    x = _WI['x']
    if x is None or not ok:
        if x is None and not ok:
            _ev('solution_family', 'pass', True, 'the system is inconsistent')
        else:
            raise _NA('settled by the solves property')
        return
    _wi_exact()
    P = _WI['params']
    null = A.ncols() - A.rank()
    for t in x:
        for p in P:
            for q in P:
                if not SR(t).diff(p).diff(q).is_trivial_zero() and not _exact_zero(SR(t).diff(p).diff(q)):
                    raise _NA('FINAL_ANSWER is not linear in its parameters')
    if P:
        try:
            J = matrix(QQbar, [[_qqbar(SR(t).diff(p)) for p in P] for t in x])
        except Exception:
            raise _NA('the parameter coefficients are not algebraic numbers')
        r = J.rank()
    else:
        r = 0
    if r != null:
        _ev('solution_family', 'fail', True, 'FINAL_ANSWER describes a %d-dimensional family of solutions, but the solution set has dimension %d' % (r, null))
    else:
        _ev('solution_family', 'pass', True, 'the parameters span the whole %d-dimensional solution set (exact)' % null)

def _wi_t4_solves():
    _wi_numeric_only()
    if _WI['x'] is None or _WI['params']:
        raise _NA('settled exactly')
    A = _WI['A'].change_ring(CDF)
    w = _wi_cnum_vec(_WI['x'])
    b = _wi_cnum_vec(_WI['b'])
    err = (A * w - b).norm()
    if err > 1e-9 * max(1.0, float(A.norm()) * w.norm(), b.norm()):
        _ev('solves', 'fail', False, 'A*x differs from b by %s' % _short(err))
    else:
        _ev('solves', 'pass', False, 'A*x = b to 1e-9 relative accuracy')

def _wi_t4_solution_family():
    _wi_numeric_only()
    ok, A = _wi_consistent()
    null = A.ncols() - A.rank()
    if null == 0:
        _ev('solution_family', 'pass', False, 'the solution is unique')
    else:
        _ev('solution_family', 'fail', False, 'the solution set has dimension %d, but a numeric FINAL_ANSWER has no free parameters' % null)

def _wi_t0_in_span():
    _wi_exact()
    V = _wi_q(_WI['V'], 'objects.vectors')
    r = V.rank()
    for v in _WI['vecs']:
        vq = _wi_q(matrix(v), 'a listed vector')
        if V.stack(vq).rank() != r:
            _ev('in_span', 'fail', True, 'the vector %s is not in the span of the given vectors' % _wi_fmt_vec(v))
            return
    if _wi_rank_list(_WI['vecs']) < len(_WI['vecs']):
        _ev('in_span', 'fail', True, 'the listed vectors are linearly dependent')
        return
    _ev('in_span', 'pass', True, 'every listed vector lies in the span and they are independent (exact)')

def _wi_t0_spans():
    r = _wi_q(_WI['V'], 'objects.vectors').rank()
    k = len(_WI['vecs'])
    if k != r:
        _ev('spans', 'fail', True, 'FINAL_ANSWER lists %d vector(s), but the span has dimension %d' % (k, r))
    else:
        _ev('spans', 'pass', True, 'the number of vectors equals the dimension %d of the span (exact rank)' % r)

def _wi_t4_in_span():
    _wi_numeric_only()
    V = _WI['V'].change_ring(CDF)
    r = _wi_q(_WI['V'], 'objects.vectors').rank()
    for v in _WI['vecs']:
        M = V.stack(matrix(CDF, [list(_wi_cnum_vec(v))]))
        sv = M.singular_values()
        if sum(1 for s in sv if s > 1e-9 * max(1, sv[0])) != r:
            _ev('in_span', 'fail', False, 'the vector %s is not in the span numerically' % _wi_fmt_vec(v))
            return
    if _wi_numeric_rank(_WI['vecs']) < len(_WI['vecs']):
        _ev('in_span', 'fail', False, 'the listed vectors are numerically dependent')
        return
    _ev('in_span', 'pass', False, 'every listed vector lies in the span to 1e-9 relative accuracy')

def _wi_t4_spans():
    raise _NA('the exact check settles the dimension')

def _wi_order(ex):
    m = 0
    if isinstance(ex.operator(), _FDeriv):
        m = len(ex.operator().parameter_set())
    for o in ex.operands():
        m = max(m, _wi_order(o))
    return m

def _wi_prep_ode():
    fname = _O.get('function')
    vname = _O.get('var')
    if not fname or not vname or vname not in _V:
        raise _ClaimError('ode_solution claims need objects.function and objects.var (listed in vars)')
    x = _V[vname]
    F = function(fname)
    r = _parse(_O.get('ode') or '', {'diff': diff, fname: F})
    if isinstance(r, bool):
        raise _ClaimError('the ODE evaluates to a constant truth value')
    r = SR(r)
    E = r.lhs() - r.rhs() if r.is_relational() else r
    if r.is_relational() and r.operator() is not _operator.eq:
        raise _ClaimError('the ODE must be an equation using ==')
    n = _wi_order(E)
    if n < 1:
        raise _ClaimError('the ODE contains no derivative of %s' % fname)
    raw = FINAL_ANSWER
    if isinstance(raw, (list, tuple)) and len(raw) == 1:
        raw = raw[0]
    raw = _named_value(raw, fname)
    if isinstance(raw, _Expr) and raw.is_relational():
        if raw.operator() is not _operator.eq or not str(raw.lhs()) == '%s(%s)' % (fname, x):
            raise _FormatError('FINAL_ANSWER must be an expression for %s(%s) or %s(%s) == expr, got %s' % (fname, x, fname, x, raw))
        raw = raw.rhs()
    if isinstance(raw, (str, bytes, list, tuple, dict)) or raw is None:
        raise _FormatError('FINAL_ANSWER must be an expression in %s, got %s' % (x, type(raw).__name__))
    try:
        y = SR(raw)
    except Exception:
        raise _FormatError('FINAL_ANSWER must be an expression in %s, got %s' % (x, type(raw).__name__))
    if 'piecewise' in str(y.operator()) or 'piecewise' in str(y):
        raise _FormatError('FINAL_ANSWER must be a single formula, not a piecewise function; give the solution for the general case of the parameters')
    if y.has(F(x)) or (fname + '(') in str(y):
        raise _FormatError('FINAL_ANSWER still contains the unknown function %s' % fname)
    params = sorted([v for v in E.variables() if v != x], key=str)
    consts = sorted([v for v in y.variables() if v != x and v not in params and str(v) not in _V], key=str)
    others = [v for v in y.variables() if v != x and v not in params and str(v) in _V]
    if others:
        raise _FormatError('FINAL_ANSWER contains the claim variables %s' % ', '.join(map(str, others)))
    try:
        res = E.substitute_function(F, y.function(x))
    except Exception as ex:
        raise _FormatError('FINAL_ANSWER could not be substituted into the ODE: %s' % ex)
    ics = []
    for k, ic in enumerate(_O.get('ics') or []):
        if not isinstance(ic, dict):
            raise _ClaimError('objects.ics[%d] must be {"order": k, "at": point, "value": value}' % k)
        o = int(ic.get('order', 0))
        at = SR(_parse(str(ic.get('at'))))
        val = SR(_parse(str(ic.get('value'))))
        lhs = y.diff(x, o) if o else y
        ics.append(('%s%s(%s) = %s' % (fname, "'" * o, at, val), SR(lhs.subs({x: at}) - val)))
    _WI.update(x=x, F=F, n=n, y=y, consts=consts, params=params, res=SR(res), ics=ics)

def _wi_ode_points(tag, count):
    x = _WI['x']
    syms = [x] + _WI['consts'] + _WI['params']
    return _points(tag, syms, count, domain='real')

def _wi_ic_points(tag):
    syms = _WI['consts'] + _WI['params']
    return _points(tag, syms, 4, domain='real') if syms else [{}]

def _wi_t0_satisfies():
    _wi_exact()
    if _exact_zero(_WI['res']):
        _ev('satisfies', 'pass', True, 'substituting FINAL_ANSWER makes the residual exactly 0')
    else:
        _ev('satisfies', 'fail', True, 'substituting FINAL_ANSWER into the ODE leaves a nonzero residual')

def _wi_t1_satisfies():
    _wi_exact()
    ok, how = _simp_zero(_WI['res'])
    if not ok:
        raise _NA('could not simplify the residual to 0')
    _ev('satisfies', 'pass', True, 'the residual simplifies to 0 (%s)' % how)

def _wi_t3_satisfies():
    _wi_exact()
    for pt in _wi_ode_points('wi-t3-ode', int(_CFG.get('interval_points', 8))):
        try:
            b = _ball(_WI['res'].subs(pt))
        except Exception:
            continue
        if not b.contains_zero():
            _ev('satisfies', 'fail', True, 'the residual at %s = %s is %s, not 0' % (_WI['x'], pt[_WI['x']], _ball_str(b)))
            return
    _ev('satisfies', 'undecided', False, 'every residual enclosure contains 0')

def _wi_t4_satisfies():
    bad = None
    used = 0
    for pt in _wi_ode_points('wi-t4-ode', int(_CFG.get('numeric_points', 20))):
        try:
            z = abs(_cnum(_WI['res'].subs(pt)))
            s = max(1, abs(_cnum(_WI['y'].subs(pt))))
        except Exception:
            continue
        used += 1
        tol = 1e-9 if _WI['inexact'] else 1e-25
        if z > max(1e-8, tol) * s:
            bad = pt
            break
        if z > tol * s:
            raise _NA('a residual is too close to call')
    if bad is not None:
        _ev('satisfies', 'fail', False, 'the residual at %s = %s is not 0 (200-bit evaluation)' % (_WI['x'], bad[_WI['x']]))
    elif used < 3:
        raise _NA('the residual could be evaluated at only %d points' % used)
    else:
        _ev('satisfies', 'pass', False, 'the residual vanishes at %d seeded points' % used)

def _wi_t0_initial_conditions():
    _wi_exact()
    for name, d in _WI['ics']:
        if not _exact_zero(d):
            _ev('initial_conditions', 'fail', True, 'FINAL_ANSWER does not satisfy %s' % name)
            return
    _ev('initial_conditions', 'pass', True, 'every initial condition holds exactly')

def _wi_t1_initial_conditions():
    _wi_exact()
    for name, d in _WI['ics']:
        ok, how = _simp_zero(d)
        if not ok:
            raise _NA('could not simplify %s to an identity' % name)
    _ev('initial_conditions', 'pass', True, 'every initial condition simplifies to an identity')

def _wi_t3_initial_conditions():
    _wi_exact()
    pts = _wi_ic_points('wi-t3-ic')
    for name, d in _WI['ics']:
        for pt in pts:
            try:
                b = _ball(d.subs(pt))
            except Exception:
                continue
            if not b.contains_zero():
                _ev('initial_conditions', 'fail', True, 'FINAL_ANSWER does not satisfy %s (off by %s)' % (name, _ball_str(b)))
                return
    _ev('initial_conditions', 'undecided', False, 'every enclosure contains 0')

def _wi_t4_initial_conditions():
    pts = _wi_ic_points('wi-t4-ic')
    tol = 1e-9 if _WI['inexact'] else 1e-25
    for name, d in _WI['ics']:
        for pt in pts:
            try:
                z = abs(_cnum(d.subs(pt)))
            except Exception:
                raise _NA('%s could not be evaluated' % name)
            if z > max(1e-8, tol):
                _ev('initial_conditions', 'fail', False, 'FINAL_ANSWER does not satisfy %s numerically' % name)
                return
    _ev('initial_conditions', 'pass', False, 'every initial condition holds numerically')

def _wi_jac():
    x, y, n, C = _WI['x'], _WI['y'], _WI['n'], _WI['consts']
    return [[SR(y.diff(x, i) if i else y).diff(c) for c in C] for i in range(n)]

def _wi_t0_general():
    k, n = len(_WI['consts']), _WI['n']
    if k < n:
        _ev('general', 'fail', True, 'FINAL_ANSWER has %d arbitrary constant(s), but the ODE has order %d, so the general solution needs %d' % (k, n, n))
        return
    _wi_exact()
    ren = {c: SR.var('wiconst%d' % i) for i, c in enumerate(_WI['consts'])}
    J = [[SR(t).subs(ren) for t in row] for row in _wi_jac()]
    syms = [_WI['x']] + list(ren.values()) + _WI['params']
    for Fr in _ratfield(syms):
        try:
            M = matrix(Fr, [[Fr(t) for t in row] for row in J])
        except Exception:
            continue
        r = M.rank()
        if r == n:
            _ev('general', 'pass', True, 'the %d constants are independent (exact rank of the derivative matrix)' % k)
        else:
            _ev('general', 'fail', True, 'the constants in FINAL_ANSWER give only %d independent degrees of freedom, but the ODE has order %d' % (r, n))
        return
    raise _NA('FINAL_ANSWER is not a rational function of the variable and the constants')

def _wi_t1_general():
    _wi_exact()
    if len(_WI['consts']) != _WI['n']:
        raise _NA('the constants are not square with the order')
    d = matrix(SR, _wi_jac()).det()
    ok, how = _simp_zero(d)
    if ok:
        _ev('general', 'fail', True, 'the constants in FINAL_ANSWER are not independent (the derivative determinant simplifies to 0)')
    else:
        raise _NA('the derivative determinant did not simplify to 0')

def _wi_t3_general():
    _wi_exact()
    import itertools as _it
    n, C = _WI['n'], _WI['consts']
    if len(C) > 8:
        raise _NA('too many constants')
    J = _wi_jac()
    for pt in _wi_ode_points('wi-t3-gen', 4):
        try:
            Jb = [[_ball(t.subs(pt)) for t in row] for row in J]
        except Exception:
            continue
        for cols in _it.combinations(range(len(C)), n):
            try:
                d = matrix(_CB, [[Jb[i][j] for j in cols] for i in range(n)]).det()
            except Exception:
                continue
            if not d.contains_zero():
                _ev('general', 'pass', True, 'a %dx%d minor of the derivative matrix is provably nonzero (ball arithmetic)' % (n, n))
                return
    raise _NA('no minor could be proved nonzero')

def _wi_t4_general():
    import itertools as _it
    n, C = _WI['n'], _WI['consts']
    if len(C) < n or len(C) > 8:
        raise _NA('not applicable')
    J = _wi_jac()
    best = 0
    for pt in _wi_ode_points('wi-t4-gen', 4):
        try:
            Jn = matrix(CDF, [[complex(_cnum(t.subs(pt))) for t in row] for row in J])
        except Exception:
            continue
        sv = Jn.singular_values()
        best = max(best, sum(1 for s in sv if s > 1e-9 * max(1, sv[0])))
    if best == n:
        _ev('general', 'pass', False, 'the constants are numerically independent')
    else:
        _ev('general', 'fail', False, 'the constants give only %d numerically independent degrees of freedom, but the order is %d' % (best, n))
'''
