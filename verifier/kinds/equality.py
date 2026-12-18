from __future__ import annotations

REQUIRED = ("value",)
SYMBOLIC = ("integrate", "diff", "simplify", "evaluate")
OPS = SYMBOLIC + ("limit", "definite_integral", "sum")
FORMAT_FN = "_eq_prepare"

ANSWER_FORMAT = "a single Sage expression for the result (not a list, string or relation); for an antiderivative any constant is accepted"

PROPERTY_TEXT = {"value": "FINAL_ANSWER equals the value the claim describes"}


def tier_entries(claim: dict, tier: int) -> list[tuple[str, str, float | None]]:
    op = (claim.get("objects") or {}).get("lhs_op")
    if op not in OPS:
        return []
    table = {
        0: [("value", "_eq_t0", None)],
        1: [("value", "_eq_t1", None)] if op in SYMBOLIC else [],
        2: [("value", "_eq_t2", 0)],
        3: [("value", "_eq_t3", None)] if op in SYMBOLIC or op == "definite_integral" else [],
        4: [("value", "_eq_t4", None)],
    }
    return table.get(tier, [])


SAGE = r'''
_EQ = {}
_EQ_LABEL = {
    'integrate': 'diff(FINAL_ANSWER) - integrand',
    'diff': 'FINAL_ANSWER - derivative of expr',
    'simplify': 'FINAL_ANSWER - expr',
    'evaluate': 'FINAL_ANSWER - expr',
}
_EQ_WHAT = {'limit': 'limit', 'definite_integral': 'definite integral', 'sum': 'sum'}

def _eq_prepare():
    op = str(_O.get('lhs_op', ''))
    if op not in ('integrate', 'diff', 'limit', 'simplify', 'evaluate', 'definite_integral', 'sum'):
        raise _ClaimError('unknown lhs_op %r' % op)
    _EQ['op'] = op
    _EQ['f'] = SR(_parse(_O['expr']))
    v = None
    if op in ('integrate', 'diff', 'limit', 'definite_integral', 'sum'):
        vname = _O.get('var') or ((_CLAIM.get('vars') or [None])[0])
        if vname not in _V:
            raise _ClaimError('objects.var must be one of the claim vars')
        v = _V[vname]
    _EQ['v'] = v
    if op == 'diff':
        _EQ['order'] = int(_O.get('order', 1))
    if op == 'limit':
        _EQ['point'] = SR(_parse(_O['point']))
        d = _O.get('dir')
        if d not in (None, '+', '-'):
            raise _ClaimError("objects.dir must be '+', '-' or absent")
        _EQ['dir'] = d
    if op in ('definite_integral', 'sum'):
        _EQ['lo'] = SR(_parse(_O['lower']))
        _EQ['hi'] = SR(_parse(_O['upper']))
        if v in _eq_bound_syms():
            u = SR.symbol('_eq_u')
            _EQ['f'] = _EQ['f'].subs({v: u})
            _EQ['v'] = v = u

    A = _named_value(FINAL_ANSWER[0] if isinstance(FINAL_ANSWER, (list, tuple)) and len(FINAL_ANSWER) == 1
                     else FINAL_ANSWER)
    if isinstance(A, (str, bytes, list, tuple, dict, set, frozenset, _Vector)) or hasattr(A, 'nrows'):
        raise _FormatError('FINAL_ANSWER must be a single expression or number, got %s' % type(A).__name__)
    try:
        A = SR(A)
    except Exception:
        raise _FormatError('FINAL_ANSWER (%s) cannot be converted to a symbolic expression' % type(A).__name__)
    if A.is_relational():
        raise _FormatError('FINAL_ANSWER must be an expression, not an equation or inequality (%s)' % A)
    if _has_unevaluated(A):
        raise _FormatError('FINAL_ANSWER still contains an unevaluated integrate/limit/sum/diff')
    extra = [s for s in A.variables() if s not in set(_V.values())]
    if extra and op != 'integrate':
        raise _FormatError('FINAL_ANSWER contains symbols that are not claim variables: %s' % ', '.join(map(str, extra)))
    if op in ('limit', 'definite_integral', 'sum') and v in A.variables():
        raise _FormatError('FINAL_ANSWER must not depend on the bound variable %s' % v)
    if _infk(A) and op not in ('limit', 'definite_integral', 'sum'):
        raise _FormatError('FINAL_ANSWER is infinite (%s)' % A)
    _EQ['A'] = A
    f = _EQ['f']
    if op == 'integrate':
        _EQ['sides'] = (diff(A, v), f)
    elif op == 'diff':
        _EQ['sides'] = (A, diff(f, v, _EQ['order']))
    elif op in ('simplify', 'evaluate'):
        _EQ['sides'] = (A, f)

def _eq_bound_syms():
    if 'lo' not in _EQ:
        return []
    return sorted(set(SR(_EQ['lo']).variables()) | set(SR(_EQ['hi']).variables()), key=str)

def _eq_fixed_bounds(what):
    syms = _eq_bound_syms()
    if syms:
        raise _NA('the bounds of the %s depend on %s' % (what, ', '.join(map(str, syms))))

def _eq_residual():
    L, R = _EQ['sides']
    return SR(L - R)

def _eq_witness(res):
    syms = res.variables()
    if not syms:
        return ''
    for pt in _points('witness', syms, 12):
        try:
            val = _qqbar(res.subs(pt))
        except Exception:
            continue
        if val != 0:
            where = ', '.join('%s = %s' % (k, _show(w)) for k, w in pt.items())
            return '; at %s it equals %s' % (where, _show(val))
    return ''

def _eq_cmp_exact(A, ref, what):
    if isinstance(ref, str):
        k = _infk(A)
        if k == ref:
            _ev('value', 'pass', True, 'FINAL_ANSWER and the exact %s are both %s' % (what, ref))
        else:
            _ev('value', 'fail', True, 'the exact %s is infinite but FINAL_ANSWER is %s' % (what, 'infinite with a different sign' if k else 'finite'))
        return
    if _infk(A):
        _ev('value', 'fail', True, 'FINAL_ANSWER is infinite but the exact %s is finite' % what)
        return
    try:
        a = _qqbar(A)
    except Exception:
        a = None
    if a is not None:
        if a == ref:
            _ev('value', 'pass', True, 'FINAL_ANSWER equals the exact %s (exact comparison over QQbar)' % what)
        else:
            _ev('value', 'fail', True, 'FINAL_ANSWER does not equal the exact %s (exact comparison over QQbar)' % what)
        return
    sep, b = _ball_vs(A, _CB(ref))
    if sep:
        _ev('value', 'fail', True, 'the exact %s is algebraic and its enclosure is disjoint from the enclosure of FINAL_ANSWER %s' % (what, _ball_str(b)))
        return
    raise _NA('FINAL_ANSWER is not algebraic and its enclosure overlaps the exact %s' % what)

def _eq_univariate_rational(f, v):
    if any(s != v for s in f.variables()):
        raise _NA('the expression has free parameters besides %s' % v)
    for F in _ratfield([v]):
        try:
            return F(f)
        except Exception:
            continue
    raise _NA('not a rational function of %s' % v)

def _eq_t0():
    op = _EQ['op']
    if op in ('integrate', 'diff', 'simplify', 'evaluate'):
        res = _eq_residual()
        if _exact_zero(res):
            _ev('value', 'pass', True, 'the residual %s is exactly 0 (exact arithmetic)' % _EQ_LABEL[op])
        else:
            _ev('value', 'fail', True, 'the residual %s is not 0 (exact arithmetic)%s' % (_EQ_LABEL[op], _eq_witness(res)))
        return
    if op == 'limit':
        return _eq_t0_limit()
    if op == 'definite_integral':
        return _eq_t0_defint()
    if op == 'sum':
        return _eq_t0_sum()

def _eq_t0_limit():
    f, v, p, A = _EQ['f'], _EQ['v'], _EQ['point'], _EQ['A']
    rf = _eq_univariate_rational(f, v)
    num, den = rf.numerator().change_ring(QQbar), rf.denominator().change_ring(QQbar)
    pk = _infk(p)
    if pk in ('+oo', '-oo'):
        dn, dd = num.degree(), den.degree()
        lc = AA(num.leading_coefficient() / den.leading_coefficient())
        if dn < dd:
            ref = QQbar(0)
        elif dn == dd:
            ref = QQbar(lc)
        else:
            s = sign(lc) * ((-1) ** (dn - dd) if pk == '-oo' else 1)
            ref = '+oo' if s > 0 else '-oo'
        return _eq_cmp_exact(A, ref, 'limit')
    if pk == 'oo':
        raise _NA('limit at unsigned infinity')
    pq = _qqbar(p)
    if den(pq) != 0:
        return _eq_cmp_exact(A, num(pq) / den(pq), 'limit')
    X = den.parent().gen()
    k = 0
    while den(pq) == 0:
        den = den // (X - pq)
        k += 1
    c = num(pq) / den(pq)
    if c.imag() != 0 or pq.imag() != 0:
        raise _NA('pole with a non-real leading coefficient')
    c = AA(c)
    d = _EQ['dir']
    if k % 2 == 0:
        ref = '+oo' if c > 0 else '-oo'
    elif d == '+':
        ref = '+oo' if c > 0 else '-oo'
    elif d == '-':
        ref = '-oo' if c > 0 else '+oo'
    else:
        raise _NA('two-sided limit at an odd-order pole (the one-sided limits differ)')
    return _eq_cmp_exact(A, ref, 'limit')

def _eq_t0_defint():
    f, v, A = _EQ['f'], _EQ['v'], _EQ['A']
    _eq_fixed_bounds('integral')
    if any(s != v for s in f.variables()):
        raise _NA('the integrand has free parameters')
    try:
        P = f.polynomial(QQbar)
    except Exception:
        raise _NA('the integrand is not a polynomial')
    if _infk(_EQ['lo']) or _infk(_EQ['hi']):
        raise _NA('infinite bounds')
    G = P.integral()
    ref = G(_qqbar(_EQ['hi'])) - G(_qqbar(_EQ['lo']))
    return _eq_cmp_exact(A, ref, 'definite integral')

def _eq_t0_sum():
    f, v, A = _EQ['f'], _EQ['v'], _EQ['A']
    _eq_fixed_bounds('sum')
    if _infk(_EQ['hi']) or _infk(_EQ['lo']):
        raise _NA('infinite sum')
    lo, hi = ZZ(_EQ['lo']), ZZ(_EQ['hi'])
    if hi - lo > 2000:
        raise _NA('more than 2000 terms')
    total = QQbar(0)
    for k in range(lo, hi + 1):
        try:
            total += _qqbar(f.subs({v: k}))
        except Exception:
            raise _NA('term %s = %s is not algebraic' % (v, k))
    return _eq_cmp_exact(A, total, 'sum')

def _eq_t1():
    ok, how = _simp_zero(_eq_residual())
    if ok:
        _ev('value', 'pass', True, 'the residual %s simplifies to 0 (%s)' % (_EQ_LABEL[_EQ['op']], how))
    else:
        _ev('value', 'undecided', False, how)

def _eq_bk_zero(b, res):
    import sympy as _sympy
    if b == 'sympy':
        return SR(_sympy.simplify(res._sympy_()))
    if b == 'giac':
        return SR(res._giac_().simplify().sage())
    if b == 'fricas':
        return SR(fricas(res).normalize().sage())
    if b == 'maxima':
        return SR(maxima(res).trigexpand().trigsimp().ratsimp().sage())
    raise ValueError('unknown backend %s' % b)

def _eq_bk_value(b, op):
    f, v = _EQ['f'], _EQ['v']
    if op == 'limit':
        kw = {str(v): _EQ['point'], 'algorithm': b}
        if _EQ['dir']:
            kw['dir'] = _EQ['dir']
        return SR(limit(f, **kw))
    if op == 'definite_integral':
        return SR(integrate(f, v, _EQ['lo'], _EQ['hi'], algorithm=b))
    if op == 'sum':
        return SR(sum(f, v, _EQ['lo'], _EQ['hi'], algorithm=b))

def _eq_same(A, B, rel=1e-25):
    syms = sorted(set(SR(A).variables()) | set(SR(B).variables()), key=str)
    if syms:
        used = 0
        for pt in _points('same', syms, 5):
            try:
                same, hint = _eq_same(SR(A).subs(pt), SR(B).subs(pt), rel)
            except Exception:
                continue
            used += 1
            if not same:
                where = ', '.join('%s = %s' % (k, w) for k, w in pt.items())
                return False, ' at %s%s' % (where, hint)
        if used == 0:
            raise ValueError('no sample point gave finite values')
        return True, ''
    ka, kb = _infk(A), _infk(B)
    if ka or kb:
        return ka == kb, ''
    a, b = _cnum(A), _cnum(B)
    d = abs(a - b) / max(1, abs(b))
    if d <= rel:
        return True, ''
    hint = ' (relative difference %.1e; FINAL_ANSWER may be a floating-point approximation, give the exact value)' % float(d) if d < 1e-6 else ' (relative difference %.1e)' % float(d)
    return False, hint

def _eq_t2():
    op = _EQ['op']
    per = float(_CFG['check_timeout'])
    if op in ('integrate', 'diff', 'simplify', 'evaluate'):
        res = _eq_residual()
        for b in _BACKENDS:
            ok, r = _guard(per, _eq_bk_zero, b, res)
            name = 'multibackend.' + b
            if not ok:
                _ev('value', 'undecided', False, '%s unavailable or failed: %s' % (b, r), name)
                continue
            if r.is_trivial_zero():
                _ev('value', 'pass', False, '%s simplifies the residual %s to 0' % (b, _EQ_LABEL[op]), name)
                continue
            nonzero = None
            for pt in _points('t2-' + b, r.variables(), 3) if r.variables() else [{}]:
                try:
                    if abs(_cnum(r.subs(pt))) > 1e-20:
                        nonzero = pt
                        break
                except Exception:
                    continue
            if nonzero is not None:
                where = ', '.join('%s = %s' % (k, w) for k, w in nonzero.items())
                _ev('value', 'fail', False, '%s reduces the residual %s to a nonzero expression%s' % (b, _EQ_LABEL[op], (' (nonzero at %s)' % where) if where else ''), name)
            else:
                _ev('value', 'undecided', False, '%s could not simplify the residual to 0' % b, name)
        return
    what = _EQ_WHAT[op]
    for b in _BACKENDS:
        name = 'multibackend.' + b
        ok, r = _guard(per, _eq_bk_value, b, op)
        if not ok:
            _ev('value', 'undecided', False, '%s unavailable or failed: %s' % (b, r), name)
            continue
        if _undefined(r) or _has_unevaluated(r) or (r.variables() and _EQ['v'] in r.variables()):
            _ev('value', 'undecided', False, '%s returned no closed form for the %s' % (b, what), name)
            continue
        try:
            same, hint = _eq_same(_EQ['A'], r)
        except Exception as ex:
            _ev('value', 'undecided', False, '%s result could not be compared: %s' % (b, ex), name)
            continue
        if same:
            _ev('value', 'pass', False, '%s computes the same %s' % (b, what), name)
        else:
            _ev('value', 'fail', False, '%s computes a different %s%s' % (b, what, hint), name)

_ANALYTIC_OPS = None

def _eq_entire_like(ex):
    ex = SR(ex)
    op = ex.operator()
    if op is None:
        return True
    name = getattr(op, '__name__', str(op))
    if op in (_operator.add, _operator.mul) or name in ('add_vararg', 'mul_vararg'):
        return all(_eq_entire_like(o) for o in ex.operands())
    if op is _operator.pow:
        b, k = ex.operands()
        if k.is_integer():
            return _eq_entire_like(b)
        if not b.variables() and b.is_positive():
            return _eq_entire_like(k)
        return False
    if name in ('exp', 'sin', 'cos', 'sinh', 'cosh'):
        return all(_eq_entire_like(o) for o in ex.operands())
    return False

def _eq_t3():
    op = _EQ['op']
    if op == 'definite_integral':
        f, v = _EQ['f'], _EQ['v']
        _eq_fixed_bounds('integral')
        if any(s != v for s in f.variables()) or _infk(_EQ['lo']) or _infk(_EQ['hi']):
            raise _NA('interval quadrature needs finite bounds and no parameters')
        if not _eq_entire_like(f):
            raise _NA('interval quadrature is only used for polynomial/exp/sin/cos/sinh/cosh integrands')
        fc = fast_callable(f, vars=[v], domain=_CB)
        val = _CB.integral(lambda z, _an: fc(z), _CB(_EQ['lo']), _CB(_EQ['hi']))
        if not _ball_finite(val):
            raise _NA('the quadrature enclosure is not finite')
        sep, b = _ball_vs(_EQ['A'], val)
        if sep:
            _ev('value', 'fail', True, 'a rigorous enclosure of the integral is disjoint from FINAL_ANSWER %s' % _ball_str(b))
        else:
            _ev('value', 'undecided', False, 'the rigorous enclosure of the integral contains FINAL_ANSWER')
        return
    res = _eq_residual()
    syms = res.variables()
    pts = _points('t3', syms, int(_CFG.get('interval_points', 8))) if syms else [{}]
    used = 0
    for pt in pts:
        try:
            b = _ball(res.subs(pt))
        except Exception:
            continue
        used += 1
        if not b.contains_zero():
            where = ', '.join('%s = %s' % (k, w) for k, w in pt.items())
            _ev('value', 'fail', True, 'the residual %s%s lies in %s, so it is not 0' % (_EQ_LABEL[op], (' at ' + where) if where else '', _ball_str(b)))
            return
    if used == 0:
        raise _NA('the residual could not be enclosed at any sample point')
    _ev('value', 'undecided', False, 'the residual enclosure contains 0 at all %d points' % used)

def _eq_t4():
    op = _EQ['op']
    if op in ('integrate', 'diff', 'simplify', 'evaluate'):
        return _eq_t4_symbolic()
    if op == 'limit':
        return _eq_t4_limit()
    if op == 'definite_integral':
        return _eq_t4_defint()
    if op == 'sum':
        return _eq_t4_sum()

def _eq_t4_symbolic():
    op = _EQ['op']
    L, R = _EQ['sides']
    syms = SR(L - R).variables()
    need = int(_CFG.get('numeric_points', 20)) if syms else 1
    tol = 1e-25
    good = 0
    for pt in (_points('t4', syms, need, tries=1500) if syms else [{}]):
        try:
            l, r = _cnum(SR(L).subs(pt)), _cnum(SR(R).subs(pt))
        except Exception:
            continue
        good += 1
        if abs(l - r) > tol * max(1, abs(l), abs(r)):
            where = ', '.join('%s = %s' % (k, w) for k, w in pt.items())
            _ev('value', 'fail', False, 'the residual %s is %s%s (200-bit evaluation, tolerance %.0e)' % (_EQ_LABEL[op], _short(l - r), (' at ' + where) if where else '', tol))
            return
    if good < need:
        _ev('value', 'undecided', False, 'only %d of %d required sample points could be evaluated' % (good, need))
        return
    _ev('value', 'pass', False, 'the residual vanishes at %d seeded points (200-bit evaluation, tolerance %.0e)' % (good, tol))

def _eq_t4_limit():
    f, v, p, A = _EQ['f'], _EQ['v'], _EQ['point'], _EQ['A']
    F = ComplexField(400)
    pk = _infk(p)
    if pk == 'oo':
        raise _NA('limit at unsigned infinity')
    if pk:
        s = 1 if pk == '+oo' else -1
        seqs = [[s * QQ(10) ** k for k in (10, 15, 20)]]
    else:
        dirs = {'+': [1], '-': [-1]}.get(_EQ['dir'], [1, -1])
        seqs = [[p + d * QQ(10) ** (-k) for k in (10, 15, 20)] for d in dirs]
    ka = _infk(A)
    verdicts = []
    for seq in seqs:
        vals = []
        for t in seq:
            try:
                vals.append(_cnum(f.subs({v: SR(t)}), F))
            except Exception:
                pass
        if len(vals) < 3:
            raise _NA('the expression could not be evaluated near the limit point')
        last = vals[-1]
        if ka:
            big = abs(last) > 1e12 and abs(vals[-1]) > abs(vals[0])
            signed_ok = ka == 'oo' or (abs(last.imag()) < 1e-30 and (last.real() > 0) == (ka == '+oo'))
            if big and signed_ok:
                verdicts.append('pass')
            elif abs(last) < 1e3 or (big and not signed_ok):
                verdicts.append('fail')
            else:
                verdicts.append('undecided')
        else:
            a = _cnum(A, F)
            err = abs(last - a) / max(1, abs(a))
            if abs(last) > 1e12:
                verdicts.append('fail')
            elif err < 1e-8:
                verdicts.append('pass')
            elif err > 1e-3 and abs(vals[-2] - a) / max(1, abs(a)) > 1e-3:
                verdicts.append('fail')
            else:
                verdicts.append('undecided')
    if 'fail' in verdicts:
        _ev('value', 'fail', False, 'evaluating the expression ever closer to the limit point does not approach FINAL_ANSWER (400-bit evaluation)')
    elif all(x == 'pass' for x in verdicts):
        _ev('value', 'pass', False, 'values at distance 1e-10, 1e-15, 1e-20 from the limit point approach FINAL_ANSWER (400-bit evaluation)')
    else:
        _ev('value', 'undecided', False, 'numerical approach to the limit point was inconclusive')

def _eq_quad(f, lo, hi, A):
    lo = lo if not _infk(lo) else -Infinity
    hi = hi if not _infk(hi) else Infinity
    val, err = numerical_integral(f, lo, hi, eps_abs=1e-14, eps_rel=1e-12)
    a = _cnum(A)
    if abs(a.imag()) > 1e-20:
        raise _NA('FINAL_ANSWER is not real')
    d = abs(a.real() - val)
    scale = max(1, abs(val))
    if d <= max(10 * err, 1e-9 * scale):
        return 'pass', d, err
    if d > max(1000 * err, 1e-5 * scale):
        return 'fail', d, err
    return 'undecided', d, err

def _eq_t4_defint():
    f, v, A = _EQ['f'], _EQ['v'], _EQ['A']
    if any(s != v for s in f.variables()):
        raise _NA('the integrand has free parameters')
    if _infk(A):
        raise _NA('FINAL_ANSWER is infinite')
    syms = _eq_bound_syms()
    if syms:
        results = []
        for pt in _points('t4-bounds', syms, 4):
            try:
                results.append((pt, _eq_quad(f, SR(_EQ['lo']).subs(pt), SR(_EQ['hi']).subs(pt), SR(A).subs(pt))))
            except _NA:
                raise
            except Exception:
                continue
        if not results:
            raise _NA('quadrature failed at every sample of the bounds')
        for pt, (verdict, d, err) in results:
            if verdict == 'fail':
                where = ', '.join('%s = %s' % (k, w) for k, w in pt.items())
                _ev('value', 'fail', False, 'adaptive quadrature at %s differs from FINAL_ANSWER by %.3e (error estimate %.1e)' % (where, float(d), float(err)))
                return
        if all(r[0] == 'pass' for _p, r in results):
            _ev('value', 'pass', False, 'adaptive quadrature agrees with FINAL_ANSWER at %d sampled values of %s' % (len(results), ', '.join(map(str, syms))))
        else:
            _ev('value', 'undecided', False, 'adaptive quadrature is too close to call at some sampled bounds')
        return
    verdict, d, err = _eq_quad(f, _EQ['lo'], _EQ['hi'], A)
    if verdict == 'pass':
        _ev('value', 'pass', False, 'adaptive quadrature agrees with FINAL_ANSWER (error estimate %.1e)' % float(err))
    elif verdict == 'fail':
        _ev('value', 'fail', False, 'adaptive quadrature differs from FINAL_ANSWER by %.3e (error estimate %.1e)' % (float(d), float(err)))
    else:
        _ev('value', 'undecided', False, 'adaptive quadrature is too close to call (difference %.1e, error estimate %.1e)' % (float(d), float(err)))

def _eq_t4_sum():
    f, v, A = _EQ['f'], _EQ['v'], _EQ['A']
    _eq_fixed_bounds('sum')
    if any(s != v for s in f.variables()):
        raise _NA('the summand has free parameters')
    if _infk(A):
        raise _NA('FINAL_ANSWER is infinite')
    if _infk(_EQ['lo']):
        raise _NA('lower bound must be finite')
    lo = ZZ(_EQ['lo'])
    a = _cnum(A)
    if not _infk(_EQ['hi']):
        hi = ZZ(_EQ['hi'])
        if hi - lo > 100000:
            raise _NA('more than 100000 terms')
        s = sum(_cnum(f.subs({v: k})) for k in range(lo, hi + 1))
        d = abs(s - a) / max(1, abs(s))
        if d <= 1e-25:
            _ev('value', 'pass', False, 'direct 200-bit summation agrees with FINAL_ANSWER')
        else:
            _ev('value', 'fail', False, 'direct 200-bit summation differs from FINAL_ANSWER (relative difference %.1e)' % float(d))
        return
    F = ComplexField(160)
    def term(k):
        z = F(f.subs({v: Integer(int(k))}))
        return _mp.mpc(str(z.real()), str(z.imag()))
    old = _mp.mp.dps
    _mp.mp.dps = int(30)
    try:
        s = _mp.nsum(term, [int(lo), _mp.inf])
    finally:
        _mp.mp.dps = old
    s = _CF(str(_mp.re(s))) + I * _CF(str(_mp.im(s)))
    d = abs(s - a) / max(1, abs(s))
    if d <= 1e-12:
        _ev('value', 'pass', False, 'series acceleration (mpmath nsum, 30 digits) agrees with FINAL_ANSWER')
    elif d > 1e-6:
        _ev('value', 'fail', False, 'series acceleration (mpmath nsum) differs from FINAL_ANSWER (relative difference %.1e)' % float(d))
    else:
        _ev('value', 'undecided', False, 'series acceleration is too close to call (relative difference %.1e)' % float(d))
'''
