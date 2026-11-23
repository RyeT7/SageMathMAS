from __future__ import annotations

REQUIRED = ("recombines", "structure")
FORMAT_FN = "_de_prepare"

_FORMATS = {
    "factorization": ("the factored polynomial: a product of factors such as (x - 1)*(x + 1)*(x^2 + 1), "
                      "or the output of factor(); every factor must be irreducible over the domain's field"),
    "partial_fractions": ("a sum of partial fractions such as 1/(2*(x - 1)) - 1/(2*(x + 1)), e.g. the output of "
                          "partial_fraction(); each denominator a power of one irreducible polynomial over the domain's field"),
    "LU": "the tuple (P, L, U) with A = P*L*U, as returned by A.LU(), or (L, U) with A = L*U",
    "QR": "the tuple (Q, R) with A = Q*R, Q having orthonormal columns and R upper triangular, as returned by A.QR()",
    "SVD": "the tuple (U, S, V) with A = U*S*V^H, U and V having orthonormal columns and S diagonal with non-negative decreasing entries",
    "diagonalization": "the tuple (P, D) with A = P*D*P^-1 and D diagonal ((D, P) as returned by A.diagonalization() is accepted); None if A is not diagonalizable over the domain's field",
}

PROPERTY_TEXT = {
    "recombines": "the factors in FINAL_ANSWER combine back to the target exactly",
    "structure": "every factor has the required form (irreducible, triangular, orthogonal, diagonal or permutation as the decomposition requires)",
}


def answer_format(objects: dict) -> str:
    return _FORMATS.get((objects or {}).get("type"), "")


def tier_entries(claim: dict, tier: int) -> list[tuple[str, str, float | None]]:
    if tier not in (0, 4):
        return []
    return [("recombines", f"_de_t{tier}_recombines", None), ("structure", f"_de_t{tier}_structure", None)]


SAGE = r'''
from sage.symbolic.operators import add_vararg as _de_add, mul_vararg as _de_mul
_DE = {}

def _de_exact():
    if _DE['inexact']:
        raise _NA('FINAL_ANSWER has floating-point entries; only the numeric check applies')

def _de_numeric_only():
    if not _DE['inexact']:
        raise _NA('the exact check settles exact answers')

def _de_field():
    return {'real': AA, 'complex': QQbar, 'rational': QQ, 'integer': ZZ}[_DOMAIN]

def _de_tuple(raw, n, names):
    if not isinstance(raw, (list, tuple)) or len(raw) not in n:
        raise _FormatError('FINAL_ANSWER must be a tuple %s, got %s' % (names, type(raw).__name__ if not isinstance(raw, (list, tuple)) else 'a sequence of length %d' % len(raw)))
    return list(raw)

def _de_poly_factors(raw):
    if hasattr(raw, 'unit') and hasattr(raw, 'value') and not isinstance(raw, _Expr):
        return SR(raw.unit()), [(SR(f), int(k)) for f, k in raw]
    if isinstance(raw, (str, bytes, list, tuple, dict)) or raw is None or (isinstance(raw, _Expr) and raw.is_relational()):
        raise _FormatError('FINAL_ANSWER must be the factored polynomial, got %s' % type(raw).__name__)
    ex = SR(raw)
    ops = ex.operands() if ex.operator() is _de_mul else [ex]
    unit = SR(1)
    out = []
    for o in ops:
        if o.is_numeric() or not o.variables():
            unit *= o
            continue
        if o.operator() is _operator.pow and o.operands()[1].is_integer() and o.operands()[1] > 0:
            out.append((o.operands()[0], int(o.operands()[1])))
        else:
            out.append((o, 1))
    return unit, out

def _de_prepare():
    t = _O.get('type')
    _DE['type'] = t
    _DE['inexact'] = _inexact(FINAL_ANSWER)
    raw = FINAL_ANSWER
    if t in ('factorization', 'partial_fractions'):
        X = [_V[n] for n in (_CLAIM.get('vars') or [])]
        if not X:
            raise _ClaimError('vars must list the polynomial variables')
        if t == 'partial_fractions' and len(X) != 1:
            raise _ClaimError('partial_fractions needs exactly one variable')
        T = _parse(_O.get('target') or '')
        if isinstance(T, bool) or (isinstance(T, _Expr) and T.is_relational()):
            raise _ClaimError('objects.target must be an expression')
        T = SR(T)
        if set(T.variables()) - set(X):
            raise _ClaimError('objects.target contains symbols that are not in vars')
        _DE.update(X=X, T=T)
        if t == 'factorization':
            unit, facs = _de_poly_factors(raw)
            for f, k in facs:
                if set(f.variables()) - set(X):
                    raise _FormatError('the factor %s contains symbols that are not in vars' % f)
            _DE.update(unit=unit, facs=facs)
        else:
            if isinstance(raw, (str, bytes, list, tuple, dict)) or raw is None or (isinstance(raw, _Expr) and raw.is_relational()):
                raise _FormatError('FINAL_ANSWER must be an expression (a sum of partial fractions), got %s' % type(raw).__name__)
            F = SR(raw)
            if set(F.variables()) - set(X):
                raise _FormatError('FINAL_ANSWER contains symbols that are not in vars')
            _DE['F'] = F
        return
    if t not in ('LU', 'QR', 'SVD', 'diagonalization'):
        raise _ClaimError('unknown decomposition type %r' % t)
    A = _claim_matrix(_O.get('target'), 'objects.target')
    _DE['A'] = A
    m, n = A.nrows(), A.ncols()
    if t == 'LU':
        parts = _de_tuple(raw, (2, 3), '(P, L, U) or (L, U)')
        mats = [_answer_matrix(p, 'FINAL_ANSWER[%d]' % i) for i, p in enumerate(parts)]
        if len(mats) == 2:
            mats = [identity_matrix(QQ, m)] + mats
        _DE['mats'] = mats
    elif t == 'QR':
        parts = _de_tuple(raw, (2,), '(Q, R)')
        _DE['mats'] = [_answer_matrix(p, 'FINAL_ANSWER[%d]' % i) for i, p in enumerate(parts)]
    elif t == 'SVD':
        parts = _de_tuple(raw, (3,), '(U, S, V)')
        _DE['mats'] = [_answer_matrix(p, 'FINAL_ANSWER[%d]' % i) for i, p in enumerate(parts)]
    else:
        if not A.is_square():
            raise _ClaimError('objects.target must be square for diagonalization')
        if raw is None:
            _DE['mats'] = None
        else:
            parts = _de_tuple(raw, (2,), '(P, D)')
            _DE['mats'] = [_answer_matrix(p, 'FINAL_ANSWER[%d]' % i, (n, n)) for i, p in enumerate(parts)]

def _de_ring():
    X = _DE['X']
    if len(X) == 1:
        return PolynomialRing(_de_field(), str(X[0]))
    return PolynomialRing(_de_field(), [str(v) for v in X])

def _de_to_poly(ex, R, what):
    try:
        return SR(ex).polynomial(ring=R)
    except Exception:
        raise _NA('%s is not a polynomial over %s' % (what, R.base_ring()))

def _de_irreducible(p):
    K = p.parent().base_ring()
    if p.degree() < 1:
        return True
    if K in (QQ, ZZ):
        f = list(p.factor())
        return len(f) == 1 and f[0][1] == 1
    if p.parent().ngens() != 1:
        raise _NA('irreducibility over %s is checked for one variable' % K)
    d = p.degree()
    if d == 1:
        return True
    if K is AA and d == 2:
        c = p.list()
        return c[1] ** 2 - 4 * c[2] * c[0] < 0
    return False

def _de_qq(M, what):
    try:
        return M.change_ring(QQbar)
    except Exception:
        raise _NA('%s is not made of algebraic numbers' % what)

def _de_t0_recombines():
    _de_exact()
    t = _DE['type']
    if t == 'factorization':
        R = _de_ring()
        T = _de_to_poly(_DE['T'], R, 'the target')
        prod = _de_to_poly(_DE['unit'], R, 'the constant factor')
        for f, k in _DE['facs']:
            prod *= _de_to_poly(f, R, 'the factor %s' % f) ** k
        if prod == T:
            _ev('recombines', 'pass', True, 'the product of the factors equals the target exactly')
        else:
            _ev('recombines', 'fail', True, 'the product of the factors in FINAL_ANSWER is not the target polynomial')
        return
    if t == 'partial_fractions':
        if _exact_zero(_DE['F'] - _DE['T']):
            _ev('recombines', 'pass', True, 'the partial fractions add up to the target exactly')
        else:
            _ev('recombines', 'fail', True, 'the partial fractions in FINAL_ANSWER do not add up to the target')
        return
    A = _de_qq(_DE['A'], 'objects.target')
    if t == 'diagonalization':
        if _DE['mats'] is None:
            ok = _de_diagonalizable(A)
            _ev('recombines', 'fail' if ok else 'pass', True, 'FINAL_ANSWER is None, but A is diagonalizable over the %s domain' % _DOMAIN if ok else 'A is not diagonalizable over the %s domain' % _DOMAIN)
            return
        a, b = [_de_qq(M, 'FINAL_ANSWER') for M in _DE['mats']]
        for P, D in ((a, b), (b, a)):
            if D.is_diagonal() and P.det() != 0 and A * P == P * D:
                _DE['PD'] = (P, D)
                _ev('recombines', 'pass', True, 'A*P = P*D with P invertible (exact)')
                return
        _ev('recombines', 'fail', True, 'FINAL_ANSWER does not satisfy A = P*D*P^-1 with P invertible and D diagonal')
        return
    mats = [_de_qq(M, 'FINAL_ANSWER') for M in _DE['mats']]
    try:
        if t == 'LU':
            prod = mats[0] * mats[1] * mats[2]
        elif t == 'QR':
            prod = mats[0] * mats[1]
        else:
            prod = mats[0] * mats[1] * mats[2].conjugate_transpose()
    except Exception as ex:
        _ev('recombines', 'fail', True, 'the factors in FINAL_ANSWER cannot be multiplied: %s' % ex)
        return
    if prod == A:
        _ev('recombines', 'pass', True, 'the factors multiply back to the target exactly')
    else:
        _ev('recombines', 'fail', True, 'the factors in FINAL_ANSWER do not multiply back to the target matrix')

def _de_diagonalizable(A):
    n = A.nrows()
    roots = A.charpoly().roots(QQbar)
    total = 0
    for r, alg in roots:
        if _DOMAIN != 'complex' and r.imag() != 0:
            return False
        if _DOMAIN in ('rational', 'integer') and AA(r).minpoly().degree() != 1:
            return False
        geo = n - (A - r * identity_matrix(QQbar, n)).rank()
        if geo != alg:
            return False
        total += alg
    return total == n

def _de_is_perm(P):
    n = P.nrows()
    if not P.is_square():
        return False
    for i in range(n):
        if sorted(P.row(i)) != [0] * (n - 1) + [1] or sorted(P.column(i)) != [0] * (n - 1) + [1]:
            return False
    return True

def _de_t0_structure():
    _de_exact()
    t = _DE['type']
    if t == 'factorization':
        R = _de_ring()
        for f, k in _DE['facs']:
            p = _de_to_poly(f, R, 'the factor %s' % f)
            if p.degree() < 1:
                continue
            if not _de_irreducible(p):
                _ev('structure', 'fail', True, 'the factor %s is not irreducible over %s' % (f, R.base_ring()))
                return
        _ev('structure', 'pass', True, 'every factor is irreducible over %s' % R.base_ring())
        return
    if t == 'partial_fractions':
        x = _DE['X'][0]
        K = {'real': AA, 'complex': QQbar, 'rational': QQ, 'integer': QQ}[_DOMAIN]
        R = PolynomialRing(K, str(x))
        F = _DE['F']
        terms = F.operands() if F.operator() is _de_add else [F]
        for term in terms:
            N = _de_to_poly(SR(term).numerator(), R, 'the numerator of %s' % term)
            D = _de_to_poly(SR(term).denominator(), R, 'the denominator of %s' % term)
            if D.degree() == 0:
                continue
            fac = list(D.factor())
            if len(fac) != 1:
                _ev('structure', 'fail', True, 'the term %s has a denominator with more than one irreducible factor over %s' % (term, K))
                return
            q, k = fac[0]
            g = N.gcd(D)
            if g.degree() > 0:
                _ev('structure', 'fail', True, 'the term %s is not in lowest terms' % term)
                return
            if N.degree() >= q.degree():
                _ev('structure', 'fail', True, 'the numerator of %s does not have lower degree than %s' % (term, q))
                return
        _ev('structure', 'pass', True, 'every term is a proper fraction over a power of one irreducible polynomial over %s' % K)
        return
    if t == 'diagonalization':
        if _DE['mats'] is None:
            A = _de_qq(_DE['A'], 'objects.target')
            ok = _de_diagonalizable(A)
            _ev('structure', 'fail' if ok else 'pass', True, 'A is diagonalizable, so None is wrong' if ok else 'None is correct')
            return
        a, b = [_de_qq(M, 'FINAL_ANSWER') for M in _DE['mats']]
        D = b if b.is_diagonal() else (a if a.is_diagonal() else None)
        if D is None:
            _ev('structure', 'fail', True, 'neither matrix in FINAL_ANSWER is diagonal')
            return
        if _DOMAIN != 'complex' and any(QQbar(d).imag() != 0 for d in D.diagonal()):
            _ev('structure', 'fail', True, 'D has entries outside the %s domain' % _DOMAIN)
            return
        _ev('structure', 'pass', True, 'D is diagonal with entries in the %s domain' % _DOMAIN)
        return
    mats = [_de_qq(M, 'FINAL_ANSWER') for M in _DE['mats']]
    if t == 'LU':
        P, L, U = mats
        if not _de_is_perm(P):
            _ev('structure', 'fail', True, 'P is not a permutation matrix')
            return
        if not L.is_square() or any(L[i, j] != 0 for i in range(L.nrows()) for j in range(i + 1, L.ncols())) or any(L[i, i] != 1 for i in range(L.nrows())):
            _ev('structure', 'fail', True, 'L is not unit lower triangular')
            return
        if any(U[i, j] != 0 for i in range(U.nrows()) for j in range(min(i, U.ncols()))):
            _ev('structure', 'fail', True, 'U is not upper triangular')
            return
        _ev('structure', 'pass', True, 'P is a permutation, L is unit lower triangular and U is upper triangular (exact)')
        return
    if t == 'QR':
        Q, R = mats
        if Q.conjugate_transpose() * Q != identity_matrix(QQbar, Q.ncols()):
            _ev('structure', 'fail', True, 'the columns of Q are not orthonormal')
            return
        if any(R[i, j] != 0 for i in range(R.nrows()) for j in range(min(i, R.ncols()))):
            _ev('structure', 'fail', True, 'R is not upper triangular')
            return
        _ev('structure', 'pass', True, 'Q has orthonormal columns and R is upper triangular (exact)')
        return
    U, S, V = mats
    if U.conjugate_transpose() * U != identity_matrix(QQbar, U.ncols()) or V.conjugate_transpose() * V != identity_matrix(QQbar, V.ncols()):
        _ev('structure', 'fail', True, 'U or V does not have orthonormal columns')
        return
    if any(S[i, j] != 0 for i in range(S.nrows()) for j in range(S.ncols()) if i != j):
        _ev('structure', 'fail', True, 'S is not diagonal')
        return
    d = [S[i, i] for i in range(min(S.nrows(), S.ncols()))]
    if any(v.imag() != 0 or AA(v) < 0 for v in d) or any(AA(a) < AA(b) for a, b in zip(d, d[1:])):
        _ev('structure', 'fail', True, 'the diagonal of S is not non-negative and decreasing')
        return
    _ev('structure', 'pass', True, 'U and V have orthonormal columns and S is a valid singular-value matrix (exact)')

def _de_cdf(M):
    return M.change_ring(CDF)

def _de_tol(*Ms):
    s = 1.0
    for M in Ms:
        s = max(s, float(M.norm()))
    return 1e-9 * s

def _de_t4_recombines():
    _de_numeric_only()
    t = _DE['type']
    if t in ('factorization', 'partial_fractions'):
        X = _DE['X']
        G = (_DE['unit'] * prod(f ** k for f, k in _DE['facs'])) if t == 'factorization' else _DE['F']
        used = 0
        for pt in _points('de-t4', X, int(_CFG.get('numeric_points', 20)), domain='real'):
            try:
                a = _cnum(G.subs(pt))
                b = _cnum(_DE['T'].subs(pt))
            except Exception:
                continue
            used += 1
            if abs(a - b) > 1e-9 * max(1, abs(b)):
                _ev('recombines', 'fail', False, 'FINAL_ANSWER differs from the target at a seeded point')
                return
        if used < 3:
            raise _NA('too few points could be evaluated')
        _ev('recombines', 'pass', False, 'FINAL_ANSWER matches the target at %d seeded points' % used)
        return
    A = _de_cdf(_DE['A'])
    if t == 'diagonalization':
        if _DE['mats'] is None:
            raise _NA('settled exactly')
        a, b = [_de_cdf(M) for M in _DE['mats']]
        for P, D in ((a, b), (b, a)):
            off = max([abs(D[i, j]) for i in range(D.nrows()) for j in range(D.ncols()) if i != j] + [0])
            if off <= _de_tol(D) and (A * P - P * D).norm() <= _de_tol(A, P, D) * max(1.0, float(P.norm())) and abs(P.det()) > 1e-12 * max(1.0, float(P.norm())) ** P.nrows():
                _ev('recombines', 'pass', False, 'A*P = P*D numerically with P invertible')
                return
        _ev('recombines', 'fail', False, 'FINAL_ANSWER does not satisfy A*P = P*D numerically')
        return
    mats = [_de_cdf(M) for M in _DE['mats']]
    try:
        if t == 'LU':
            prodm = mats[0] * mats[1] * mats[2]
        elif t == 'QR':
            prodm = mats[0] * mats[1]
        else:
            prodm = mats[0] * mats[1] * mats[2].conjugate_transpose()
    except Exception as ex:
        _ev('recombines', 'fail', False, 'the factors cannot be multiplied: %s' % ex)
        return
    err = (prodm - A).norm()
    if err <= 1e-9 * max([1.0] + [float(M.norm()) for M in mats]) ** len(mats):
        _ev('recombines', 'pass', False, 'the factors multiply back to the target to 1e-9 relative accuracy')
    else:
        _ev('recombines', 'fail', False, 'the factors differ from the target by %s' % _short(err))

def _de_t4_structure():
    _de_numeric_only()
    t = _DE['type']
    if t in ('factorization', 'partial_fractions') or _DE['mats'] is None:
        raise _NA('irreducibility and diagonalizability are not checked numerically')
    mats = [_de_cdf(M) for M in _DE['mats']]
    def tri_upper(M):
        return max([abs(M[i, j]) for i in range(M.nrows()) for j in range(min(i, M.ncols()))] + [0]) <= _de_tol(M)
    def ortho(M):
        return (M.conjugate_transpose() * M - identity_matrix(CDF, M.ncols())).norm() <= 1e-9 * M.ncols()
    if t == 'diagonalization':
        a, b = mats
        ok = any(max([abs(D[i, j]) for i in range(D.nrows()) for j in range(D.ncols()) if i != j] + [0]) <= _de_tol(D) for D in (a, b))
        _ev('structure', 'pass' if ok else 'fail', False, 'one matrix is diagonal' if ok else 'neither matrix is diagonal')
        return
    if t == 'LU':
        P, L, U = mats
        okP = all(min(abs(v), abs(v - 1)) <= 1e-12 for v in P.list())
        okL = tri_upper(L.transpose()) and all(abs(L[i, i] - 1) <= 1e-9 for i in range(L.nrows()))
        ok = okP and okL and tri_upper(U)
        _ev('structure', 'pass' if ok else 'fail', False, 'P, L and U have the required forms numerically' if ok else 'P, L or U does not have the required form')
        return
    if t == 'QR':
        Q, R = mats
        ok = ortho(Q) and tri_upper(R)
        _ev('structure', 'pass' if ok else 'fail', False, 'Q is orthonormal and R is upper triangular numerically' if ok else 'Q is not orthonormal or R is not upper triangular')
        return
    U, S, V = mats
    d = [S[i, i] for i in range(min(S.nrows(), S.ncols()))]
    off = max([abs(S[i, j]) for i in range(S.nrows()) for j in range(S.ncols()) if i != j] + [0])
    okS = off <= _de_tol(S) and all(abs(v.imag()) <= 1e-12 and v.real() >= -1e-12 for v in d) and all(d[i].real() >= d[i + 1].real() - 1e-9 for i in range(len(d) - 1))
    ok = ortho(U) and ortho(V) and okS
    _ev('structure', 'pass' if ok else 'fail', False, 'U, S and V have the required forms numerically' if ok else 'U or V is not orthonormal, or S is not a valid singular-value matrix')
'''
