from __future__ import annotations

from ._univariate import SAGE_UNIVARIATE

REQUIRED = ("optimal", "points")
FORMAT_FN = "_op_prepare"

ANSWER_FORMAT = ("a dict {'value': v, 'points': [p, ...]}: v is the minimum or maximum value of the objective "
                 "(-oo or oo when it is unbounded); points lists the points where that value is attained, each a "
                 "number for one variable or a tuple in the order of vars for several; points = [] when the value "
                 "is unbounded or not attained")

PROPERTY_TEXT = {
    "optimal": "FINAL_ANSWER['value'] is the minimum or maximum (infimum or supremum) of the objective over the feasible set",
    "points": "every point in FINAL_ANSWER['points'] is feasible and the objective there equals FINAL_ANSWER['value'] "
              "(for one variable the list must contain every such point)",
}


def tier_entries(claim: dict, tier: int) -> list[tuple[str, str, float | None]]:
    table = {
        0: [("optimal", "_op_t0_optimal", None), ("points", "_op_t0_points", None)],
        2: [("optimal", "_op_t2_optimal", None)],
        3: [("optimal", "_op_t3_optimal", None), ("points", "_op_t3_points", None)],
        4: [("optimal", "_op_t4_optimal", None), ("points", "_op_t4_points", None)],
    }
    return table.get(tier, [])


SAGE = SAGE_UNIVARIATE + r'''
_OP = {}
_OP_OPS = (_operator.gt, _operator.ge, _operator.lt, _operator.le, _operator.eq)

def _op_prepare():
    if _DOMAIN != 'real':
        raise _ClaimError('optimum claims must use the real domain, got %r' % _DOMAIN)
    names = list(_CLAIM.get('vars') or [])
    if not names:
        raise _ClaimError('vars must list the variables of the objective')
    X = [_V[n] for n in names]
    sense = _O.get('sense')
    if sense not in ('min', 'max'):
        raise _ClaimError("objects.sense must be 'min' or 'max'")
    src = _O.get('objective')
    if not src:
        raise _ClaimError('objects.objective is missing')
    f = _parse(src)
    if isinstance(f, bool) or (isinstance(f, _Expr) and f.is_relational()):
        raise _ClaimError('the objective %r must be an expression, not a relation' % src)
    f = SR(f)
    if set(f.variables()) - set(X):
        raise _ClaimError('the objective contains symbols that are not in vars')
    cons = []
    for s in list(_O.get('constraints') or []):
        r = _parse(s)
        if isinstance(r, bool) or not (isinstance(r, _Expr) and r.is_relational()) or r.operator() not in _OP_OPS:
            raise _ClaimError('constraint %r must use <, <=, >, >= or ==' % s)
        g = SR(r.lhs() - r.rhs())
        if set(g.variables()) - set(X):
            raise _ClaimError('constraint %r contains symbols that are not in vars' % s)
        cons.append((r.operator(), g, s))
    raw = FINAL_ANSWER
    if not isinstance(raw, dict) or set(raw) != set(['value', 'points']):
        raise _FormatError("FINAL_ANSWER must be a dict with exactly the keys 'value' and 'points', got %s" % (type(raw).__name__ if not isinstance(raw, dict) else sorted(map(str, raw))))
    v = raw['value']
    if isinstance(v, (str, bytes, list, tuple, dict)) or (isinstance(v, _Expr) and v.is_relational()):
        raise _FormatError("FINAL_ANSWER['value'] must be a number, got %s" % type(v).__name__)
    try:
        v = SR(v)
    except Exception:
        raise _FormatError("FINAL_ANSWER['value'] must be a number, got %s" % type(raw['value']).__name__)
    k = _infk(v)
    if k == 'oo':
        raise _FormatError("FINAL_ANSWER['value'] must be -oo or +oo, not unsigned infinity")
    if not k:
        if v.variables():
            raise _FormatError("FINAL_ANSWER['value'] = %s is not a number: it contains %s" % (v, ', '.join(map(str, v.variables()))))
        if _undefined(v):
            raise _FormatError("FINAL_ANSWER['value'] is undefined")
    pts = raw['points']
    if isinstance(pts, (str, bytes, dict)) or not isinstance(pts, (list, tuple, set, frozenset)):
        raise _FormatError("FINAL_ANSWER['points'] must be a list, got %s" % type(pts).__name__)
    pts = [_parse_point(p, X) for p in (sorted(pts, key=str) if isinstance(pts, (set, frozenset)) else pts)]
    if len(pts) > 100:
        raise _FormatError("FINAL_ANSWER['points'] lists more than 100 points")
    if k and pts:
        raise _FormatError("FINAL_ANSWER['points'] must be empty when FINAL_ANSWER['value'] is infinite")
    sg = 1 if sense == 'min' else -1
    if k:
        gk = '-oo' if (k == '-oo') == (sg == 1) else '+oo'
    else:
        gk = None
    _OP.update(X=X, f=f, g=sg * f, sg=sg, sense=sense, cons=cons, value=v, gk=gk, gv=None if k else sg * v, pts=pts)

def _op_once(key, fn):
    if key not in _OP:
        try:
            _OP[key] = ('ok', fn())
        except _NA as ex:
            _OP[key] = ('na', str(ex))
    st, val = _OP[key]
    if st == 'na':
        raise _NA(val)
    return val

def _op_fmt(pt):
    X = _OP['X']
    def one(w):
        try:
            q = QQ(w)
            if q.denominator() > 10**4:
                return '%s (approximately)' % _short(q, 12)
            return str(q)
        except Exception:
            pass
        if isinstance(w, _Expr):
            return str(w)
        try:
            return str(QQbar(w).radical_expression())
        except Exception:
            return _short(w, 12)
    if len(X) == 1:
        return '%s = %s' % (X[0], one(pt[0]))
    return '(%s) = (%s)' % (', '.join(map(str, X)), ', '.join(one(w) for w in pt))

def _op_word():
    return 'smaller' if _OP['sg'] == 1 else 'larger'

def _op_sub(pt):
    return dict(zip(_OP['X'], [SR(w) for w in pt]))

def _op_cmp(a, b):
    ka = a if isinstance(a, str) else None
    kb = b if isinstance(b, str) else None
    rank = {'-oo': -1, '+oo': 1}
    if ka or kb:
        ra = rank.get(ka, 0)
        rb = rank.get(kb, 0)
        if ra != rb:
            return (ra > rb) - (ra < rb)
        return 0
    return (a > b) - (a < b)

def _op_claimed_aa():
    if _OP['gk']:
        return _OP['gk']
    try:
        return AA(_OP['gv'])
    except Exception:
        raise _NA("FINAL_ANSWER['value'] is not an algebraic number")

def _op_feasible_exact1(p):
    x = _OP['X'][0]
    return _uv_truth_exact(_OP['cons'], x, p)

def _op_g_exact1(p):
    return _uv_aa(_OP['g'], _OP['X'][0], p)

def _op_branch_at(ex, x, m):
    terms = _uv_abs_terms(ex, x, [])
    signs = [1 if _uv_aa(t.operands()[0], x, m) >= 0 else -1 for t in terms]
    b = SR(_uv_branch(ex, x, terms, signs))
    R = PolynomialRing(AA, str(x))
    try:
        N = R(b.numerator().polynomial(AA))
        D = R(b.denominator().polynomial(AA))
    except Exception:
        raise _NA('%s is not a rational function with algebraic coefficients' % ex)
    G = N.gcd(D)
    return N // G, D // G

def _op_limit(x, end, m):
    N, D = _op_branch_at(_OP['g'], x, m)
    s = (N(m) / D(m)).sign()
    if end in ('-oo', '+oo'):
        dn, dd = N.degree(), D.degree()
        if N == 0:
            return AA(0)
        if dn > dd:
            far = s
            return '+oo' if far > 0 else '-oo'
        if dn == dd:
            return N.leading_coefficient() / D.leading_coefficient()
        return AA(0)
    if D(end) != 0:
        return N(end) / D(end)
    return '+oo' if s > 0 else '-oo'

def _op_t0_run1():
    x = _OP['X'][0]
    g = _OP['g']
    extra = []
    for b in _uv_branches(g, x):
        extra += _uv_real_roots(SR(b).diff(x))
    crit = _uv_critical([g] + [c[1] for c in _OP['cons']], x, extra)
    cands = []
    attained = []
    for c in crit:
        ok, _w = _op_feasible_exact1(c)
        if not ok:
            continue
        try:
            v = _op_g_exact1(c)
        except ZeroDivisionError:
            continue
        cands.append(v)
        attained.append((c, v))
    gaps = []
    if crit:
        gaps.append(('-oo', crit[0], crit[0] - 1))
        for a, b in zip(crit, crit[1:]):
            gaps.append((a, b, (a + b) / 2))
        gaps.append((crit[-1], '+oo', crit[-1] + 1))
    else:
        gaps.append(('-oo', '+oo', AA(0)))
    probes = []
    for a, b, m in gaps:
        ok, _w = _op_feasible_exact1(m)
        if not ok:
            continue
        la = _op_limit(x, a, m)
        lb = _op_limit(x, b, m)
        cands += [la, lb]
        if not isinstance(la, str) and not isinstance(lb, str) and la == lb:
            attained.append((m, la))
        probes.append((a, b, m))
    if not cands:
        T = '+oo'
    else:
        T = cands[0]
        for c in cands[1:]:
            if _op_cmp(c, T) < 0:
                T = c
    flat_at_T = any(not isinstance(T, str) and v == T and not any(m == c for c in crit) for m, v in attained)
    M = [c for c, v in attained if not isinstance(T, str) and v == T and any(c == q for q in crit)]
    return {'T': T, 'M': M, 'flat': flat_at_T, 'crit': crit, 'probes': probes}

def _op_better_point1(res, claimed):
    x = _OP['X'][0]
    T = res['T']
    tries = []
    for a, b, m in res['probes']:
        tries.append(m)
        if isinstance(a, str) and isinstance(b, str):
            tries += [AA(10) ** k for k in range(1, 7)] + [-AA(10) ** k for k in range(1, 7)]
        elif isinstance(a, str):
            tries += [b - AA(10) ** k for k in range(1, 7)] + [b - AA(2) ** (-k) for k in range(1, 8)]
        elif isinstance(b, str):
            tries += [a + AA(10) ** k for k in range(1, 7)] + [a + AA(2) ** (-k) for k in range(1, 8)]
        else:
            for k in range(1, 8):
                tries += [a + (b - a) / 2 ** k, b - (b - a) / 2 ** k]
    for p in tries:
        ok, _w = _op_feasible_exact1(p)
        if not ok:
            continue
        try:
            v = _op_g_exact1(p)
        except ZeroDivisionError:
            continue
        if _op_cmp(v, claimed) < 0 and (isinstance(T, str) or v != T):
            return p, v
    return None, None

def _op_t0_optimal():
    if len(_OP['X']) != 1:
        _op_t0_optimal_multi()
        return
    res = _op_once('t0', _op_t0_run1)
    claimed = _op_claimed_aa()
    T = res['T']
    how = 'exact analysis at %d critical points, the feasible endpoints and the limits in between' % len(res['crit'])
    c = _op_cmp(claimed, T)
    if c == 0:
        _ev('optimal', 'pass', True, "FINAL_ANSWER['value'] is the exact %s of the objective over the feasible set (%s)" % ('infimum' if _OP['sg'] == 1 else 'supremum', how))
        return
    if c > 0:
        p, v = _op_better_point1(res, claimed)
        if p is not None:
            _ev('optimal', 'fail', True, "the feasible point %s gives the objective value %s, which is %s than FINAL_ANSWER['value'] (%s)" % (_op_fmt((p,)), _short(_OP['sg'] * v, 12), _op_word(), how))
        else:
            _ev('optimal', 'fail', True, "some feasible points give a %s objective value than FINAL_ANSWER['value'] (%s)" % (_op_word(), how))
        return
    if claimed == '-oo':
        msg = "the objective is bounded on the feasible set, so FINAL_ANSWER['value'] = %s is wrong" % _OP['value']
    elif T == '+oo':
        msg = "the feasible set is empty, so no point reaches FINAL_ANSWER['value']"
    else:
        msg = "no feasible point has an objective value as %s as FINAL_ANSWER['value'], nor does the objective approach it" % ('small' if _OP['sg'] == 1 else 'large')
    _ev('optimal', 'fail', True, '%s (%s)' % (msg, how))

def _op_points_exact_multi():
    out = []
    for pt in _OP['pts']:
        sub = _op_sub(pt)
        for op, g, s in _OP['cons']:
            try:
                v = AA(SR(g).subs(sub))
            except (ZeroDivisionError, ValueError) as ex:
                if 'division by zero' in str(ex) or isinstance(ex, ZeroDivisionError):
                    return ('fail', '%s is outside the domain of the constraint %s' % (_op_fmt(pt), s))
                raise _NA('the constraint %s at %s is not an algebraic number' % (s, _op_fmt(pt)))
            except Exception:
                raise _NA('the constraint %s at %s is not an algebraic number' % (s, _op_fmt(pt)))
            if not _uv_holds(op, v.sign()):
                return ('fail', '%s does not satisfy the constraint %s' % (_op_fmt(pt), s))
        try:
            v = AA(SR(_OP['g']).subs(sub))
        except (ZeroDivisionError, ValueError) as ex:
            if 'division by zero' in str(ex) or isinstance(ex, ZeroDivisionError):
                return ('fail', 'the objective is undefined at %s' % _op_fmt(pt))
            raise _NA('the objective at %s is not an algebraic number' % _op_fmt(pt))
        except Exception:
            raise _NA('the objective at %s is not an algebraic number' % _op_fmt(pt))
        out.append((pt, v))
    return ('ok', out)

def _op_t0_points():
    claimed = _op_claimed_aa()
    if not _OP['pts']:
        if isinstance(claimed, str):
            _ev('points', 'pass', True, "FINAL_ANSWER['value'] is infinite and FINAL_ANSWER['points'] is empty")
            return
        if len(_OP['X']) != 1:
            raise _NA('cannot decide whether the optimum is attained for several variables')
        res = _op_once('t0', _op_t0_run1)
        if _op_cmp(claimed, res['T']) != 0:
            raise _NA("FINAL_ANSWER['value'] is not the optimum, so attainment is not checked")
        if res['M'] or res['flat']:
            _ev('points', 'fail', True, "the optimum is attained at a feasible point, but FINAL_ANSWER['points'] is empty")
        else:
            _ev('points', 'pass', True, "the optimum is not attained and FINAL_ANSWER['points'] is empty")
        return
    st, data = _op_points_exact_multi()
    if st == 'fail':
        _ev('points', 'fail', True, data)
        return
    for pt, v in data:
        if v != claimed:
            _ev('points', 'fail', True, "the objective at %s is %s, not FINAL_ANSWER['value']" % (_op_fmt(pt), _short(_OP['sg'] * v, 12)))
            return
    if len(_OP['X']) != 1:
        _ev('points', 'pass', True, "every listed point is feasible and attains FINAL_ANSWER['value'] (exact arithmetic)")
        return
    res = _op_once('t0', _op_t0_run1)
    if _op_cmp(claimed, res['T']) != 0:
        _ev('points', 'pass', True, "every listed point is feasible and attains FINAL_ANSWER['value'] (exact arithmetic)")
        return
    if res['flat']:
        raise _NA('the objective is constant on an interval, so the optimum is attained at infinitely many points')
    listed = [AA(pt[0]) for pt in _OP['pts']]
    missing = [c for c in res['M'] if c not in listed]
    if missing:
        _ev('points', 'fail', True, "FINAL_ANSWER['points'] lists %d of the %d points where the optimum is attained" % (len(res['M']) - len(missing), len(res['M'])))
    else:
        _ev('points', 'pass', True, 'all %d points where the optimum is attained are listed (exact analysis)' % len(res['M']))

def _op_convex_qp():
    X = _OP['X']
    if any(op is not _operator.eq for op, h, s in _OP['cons']):
        return None
    R = PolynomialRing(QQ, [str(v) for v in X])
    try:
        G = R(SR(_OP['g']).expand())
        H = [R(SR(h).expand()) for op, h, s in _OP['cons']]
    except Exception:
        return None
    if G.degree() > 2 or any(h.degree() > 1 for h in H):
        return None
    gens = R.gens()
    Hess = matrix(QQ, [[QQ(G.derivative(a).derivative(b)) for b in gens] for a in gens])
    if any(r < 0 for r in Hess.charpoly().roots(AA, multiplicities=False)):
        return None
    lams = [SR.var('oplam%d' % i) for i in range(len(H))]
    U = list(X) + lams
    L = SR(_OP['g']) - sum(l * SR(h) for l, (op, h, s) in zip(lams, _OP['cons']))
    E = [L.diff(v) for v in X] + [SR(h) for op, h, s in _OP['cons']]
    zero = {u: 0 for u in U}
    A = matrix(QQ, [[QQ(e.diff(u)) for u in U] for e in E])
    b = vector(QQ, [-QQ(e.subs(zero)) for e in E])
    try:
        z = A.solve_right(b)
    except ValueError:
        if H:
            C = matrix(QQ, [[QQ(SR(h).diff(v)) for v in X] for op, h, s in _OP['cons']])
            c = vector(QQ, [-QQ(SR(h).subs({v: 0 for v in X})) for op, h, s in _OP['cons']])
            try:
                C.solve_right(c)
            except ValueError:
                return '+oo'
        return '-oo'
    pt = {v: z[i] for i, v in enumerate(X)}
    return AA(SR(_OP['g']).subs(pt))

def _op_t0_optimal_multi():
    claimed = _op_claimed_aa()
    T = _op_convex_qp()
    if T is not None:
        how = 'the objective is a convex quadratic and the constraints are linear, so the Lagrange conditions are exact'
        c = _op_cmp(claimed, T)
        if c == 0:
            _ev('optimal', 'pass', True, "FINAL_ANSWER['value'] is the exact optimum (%s)" % how)
        elif c > 0:
            _ev('optimal', 'fail', True, "some feasible points give a %s objective value than FINAL_ANSWER['value'] (%s)" % (_op_word(), how))
        else:
            _ev('optimal', 'fail', True, "no feasible point has an objective value as %s as FINAL_ANSWER['value'] (%s)" % ('small' if _OP['sg'] == 1 else 'large', how))
        return
    if claimed == '-oo':
        raise _NA('nothing is better than -oo; unboundedness of several variables is not proved exactly')
    X = _OP['X']
    eqs = [g for op, g, s in _OP['cons'] if op is _operator.eq]
    lams = [SR.var('oplam%d' % i) for i in range(len(eqs))]
    L = _OP['g'] - sum(l * h for l, h in zip(lams, eqs))
    sys = [L.diff(v) for v in X] + eqs
    names = [str(v) for v in X] + [str(l) for l in lams]
    R = PolynomialRing(QQ, names)
    try:
        polys = [R(SR(p).numerator().expand()) for p in sys]
    except Exception:
        raise _NA('the objective and the equality constraints are not polynomials over QQ')
    I = R.ideal(polys)
    if I.dimension() != 0:
        raise _NA('the Lagrange system does not have finitely many solutions')
    gens = R.gens()
    for sol in I.variety(QQbar):
        pt = [sol[gens[i]] for i in range(len(X))]
        if any(w.imag() != 0 for w in pt):
            continue
        pt = tuple(SR(AA(w)) for w in pt)
        sub = _op_sub(pt)
        ok = True
        for op, g, s in _OP['cons']:
            try:
                v = AA(SR(g).subs(sub))
            except Exception:
                ok = False
                break
            if not _uv_holds(op, v.sign()):
                ok = False
                break
        if not ok:
            continue
        try:
            v = AA(SR(_OP['g']).subs(sub))
        except Exception:
            continue
        if _op_cmp(v, claimed) < 0:
            _ev('optimal', 'fail', True, "a feasible critical point of the Lagrange conditions gives a %s objective value than FINAL_ANSWER['value'] (exact arithmetic)" % _op_word())
            return
    raise _NA('no feasible critical point beats the claimed value; global optimality for several variables is not proved exactly')

def _op_sympy_value():
    import sympy as _sy
    from sympy.calculus.util import minimum as _symin
    x = _OP['X'][0]
    xs = x._sympy_()
    S = _sy.S.Reals
    for op, g, s in _OP['cons']:
        gs = g._sympy_()
        if op is _operator.eq:
            sol = _sy.solveset(_sy.Eq(gs, 0), xs, _sy.S.Reals)
        else:
            rel = {_operator.gt: gs > 0, _operator.ge: gs >= 0, _operator.lt: gs < 0, _operator.le: gs <= 0}[op]
            sol = _sy.solvers.inequalities.solve_univariate_inequality(rel, xs, relational=False)
        S = _sy.Intersection(S, sol)
    return _symin(_OP['g']._sympy_(), xs, S)

def _op_t2_optimal():
    if 'sympy' not in _BACKENDS:
        raise _NA('sympy is not among the configured backends')
    if len(_OP['X']) != 1:
        raise _NA('the sympy comparison is implemented for one variable')
    ok, m = _guard(float(_CFG['check_timeout']), _op_sympy_value)
    name = 'multibackend.sympy'
    if not ok:
        _ev('optimal', 'undecided', False, 'sympy failed: %s' % m, name)
        return
    import sympy as _sy
    if m in (_sy.oo, -_sy.oo):
        ref = '+oo' if m == _sy.oo else '-oo'
        same = _OP['gk'] == ref
    elif _OP['gk']:
        same = False
    else:
        try:
            a = _cnum(SR(m._sage_())).real()
            b = _cnum(_OP['gv']).real()
        except Exception:
            _ev('optimal', 'undecided', False, 'sympy returned %s, which could not be evaluated' % m, name)
            return
        same = abs(a - b) <= 1e-20 * max(1, abs(a))
    if same:
        _ev('optimal', 'pass', False, "sympy's minimum over the feasible set agrees with FINAL_ANSWER['value']", name)
    else:
        _ev('optimal', 'fail', False, "sympy's minimum over the feasible set differs from FINAL_ANSWER['value']", name)

def _op_probe_points(tag, count):
    X = _OP['X']
    out = [tuple(p[v] for v in X) for p in _points(tag, X, count, domain='real')]
    for pt in _OP['pts']:
        try:
            q = [QQ(RealField(200)(_cnum(w).real())) for w in pt]
        except Exception:
            continue
        for d in (QQ(1) / 10**3, QQ(1) / 10**6):
            for i in range(len(X)):
                for s in (-1, 1):
                    r = list(q)
                    r[i] = r[i] + s * d
                    out.append(tuple(r))
    if len(X) == 1:
        out += [(QQ(k),) for k in (-1000, -100, -10, 0, 10, 100, 1000)]
    return out

def _op_t3_optimal():
    if _OP['gk'] == '-oo':
        raise _NA('nothing is better than -oo')
    for pt in _op_probe_points('op-t3', int(_CFG.get('interval_points', 8)) * 3):
        sub = _op_sub(pt)
        t, _w = _uv_truth_ball(_OP['cons'], sub)
        if t is not True:
            continue
        try:
            b = _ball(SR(_OP['g']).subs(sub))
        except Exception:
            continue
        if not b.imag().contains_zero():
            continue
        if _OP['gk'] == '+oo':
            _ev('optimal', 'fail', True, "%s is feasible, so the feasible set is not empty (ball arithmetic)" % _op_fmt(pt))
            return
        d = (b - _ball(_OP['gv'])).real()
        if d < 0:
            _ev('optimal', 'fail', True, "the feasible point %s gives the objective value %s, which is %s than FINAL_ANSWER['value'] (ball arithmetic)" % (_op_fmt(pt), _ball_str(_OP['sg'] * b), _op_word()))
            return
    _ev('optimal', 'undecided', False, 'no seeded feasible point beats the claimed value (ball arithmetic)')

def _op_t3_points():
    if not _OP['pts']:
        raise _NA('no points listed')
    for pt in _OP['pts']:
        sub = _op_sub(pt)
        t, why = _uv_truth_ball(_OP['cons'], sub)
        if t is False:
            _ev('points', 'fail', True, '%s does not satisfy the constraints%s (ball arithmetic)' % (_op_fmt(pt), why))
            return
        try:
            b = _ball(SR(_OP['g']).subs(sub)) - _ball(_OP['gv'])
        except Exception:
            continue
        if not b.contains_zero():
            _ev('points', 'fail', True, "the objective at %s is %s, not FINAL_ANSWER['value'] (ball arithmetic)" % (_op_fmt(pt), _ball_str(_OP['sg'] * (b + _ball(_OP['gv'])))))
            return
    _ev('points', 'undecided', False, 'every listed point is consistent with the constraints and the value (ball arithmetic)')

def _op_gnum(pt):
    try:
        z = _cnum(SR(_OP['g']).subs(_op_sub(pt)))
    except Exception:
        return None
    if abs(z.imag()) > 1e-30 * max(1, abs(z)):
        return None
    return z.real()

def _op_local_points():
    X = _OP['X']
    n = len(X)
    eqs = [g for op, g, s in _OP['cons'] if op is _operator.eq]
    lams = [SR.var('opmu%d' % i) for i in range(len(eqs))]
    L = _OP['g'] - sum(l * h for l, h in zip(lams, eqs))
    allv = list(X) + lams
    sys = [L.diff(v) for v in X] + eqs
    try:
        fcs = [fast_callable(SR(p), vars=allv, domain=RDF) for p in sys]
    except Exception:
        return []
    m = len(allv)
    def h(*z):
        vals = [float(f(*[float(t) for t in z])) for f in fcs]
        return vals[0] if m == 1 else vals
    rng = _rng('op-t4-local')
    out = []
    for _k in range(max(10, int(_CFG.get('root_starts', 60)) // 2)):
        z0 = [_mp.mpf(rng.uniform(-10, 10)) for _v in allv]
        try:
            r = _mp.findroot(h, z0[0] if m == 1 else tuple(z0))
        except Exception:
            continue
        r = [float(r)] if m == 1 else [float(t) for t in (r if isinstance(r, (list, tuple)) else list(r))]
        if any(not (t == t) or abs(t) > 1e6 for t in r):
            continue
        out.append(tuple(QQ(RealField(200)(t)) for t in r[:n]))
    if n == 1:
        for c in _uv_num_roots([g for op, g, s in _OP['cons']], X[0], 'op-t4-bnd', 20):
            q = QQ(RealField(200)(c))
            for d in (0, QQ(1) / 10**9, -QQ(1) / 10**9):
                out.append((q + d,))
    return out

def _op_t4_run():
    X = _OP['X']
    cands = list(_op_probe_points('op-t4', int(_CFG.get('numeric_points', 20)) * 5)) + _op_local_points() + list(_OP['pts'])
    best = None
    best_pt = None
    for pt in cands:
        t, _w = _uv_truth_num(_OP['cons'], _op_sub(pt))
        if t is not True:
            continue
        v = _op_gnum(pt)
        if v is None:
            continue
        if best is None or v < best:
            best, best_pt = v, pt
    return best, best_pt, len(cands)

def _op_t4_optimal():
    best, best_pt, n = _op_once('t4', _op_t4_run)
    how = 'seeded search: %d samples, local critical points and boundary points' % n
    if _OP['gk'] == '+oo':
        if best is None:
            _ev('optimal', 'pass', False, 'no feasible point found (%s)' % how)
        else:
            _ev('optimal', 'fail', False, 'a feasible point exists (%s)' % how)
        return
    if best is None:
        raise _NA('no feasible point found by the seeded search')
    if _OP['gk'] == '-oo':
        if best < -1e8:
            _ev('optimal', 'pass', False, 'the objective reaches values beyond 1e8 in magnitude in the %s direction (%s)' % ('negative' if _OP['sg'] == 1 else 'positive', how))
        else:
            raise _NA('the search did not find very large objective values')
        return
    gv = _cnum(_OP['gv']).real()
    tol = 1e-9 * max(1, abs(gv))
    if best < gv - tol:
        _ev('optimal', 'fail', False, "the feasible point %s gives the objective value about %s, which is %s than FINAL_ANSWER['value'] (%s)" % (_op_fmt(best_pt), _short(_OP['sg'] * best, 12), _op_word(), how))
    elif best <= gv + tol:
        _ev('optimal', 'pass', False, "no feasible point found beats FINAL_ANSWER['value'], and it is reached (%s)" % how)
    else:
        raise _NA("the search found no point near FINAL_ANSWER['value']")

def _op_t4_points():
    if not _OP['pts']:
        raise _NA('no points listed')
    gv = _cnum(_OP['gv']).real()
    for pt in _OP['pts']:
        t, why = _uv_truth_num(_OP['cons'], _op_sub(pt))
        if t is False:
            _ev('points', 'fail', False, '%s does not satisfy the constraints%s (200-bit evaluation)' % (_op_fmt(pt), why))
            return
        v = _op_gnum(pt)
        if v is None:
            raise _NA('the objective at %s could not be evaluated' % _op_fmt(pt))
        if abs(v - gv) > 1e-8 * max(1, abs(gv)):
            _ev('points', 'fail', False, "the objective at %s is about %s, not FINAL_ANSWER['value']" % (_op_fmt(pt), _short(_OP['sg'] * v, 12)))
            return
    _ev('points', 'pass', False, "every listed point is feasible and attains FINAL_ANSWER['value'] (200-bit evaluation)")
'''
