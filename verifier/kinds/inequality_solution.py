from __future__ import annotations

from ._univariate import SAGE_UNIVARIATE

REQUIRED = ("soundness", "completeness")
FORMAT_FN = "_iq_prepare"

ANSWER_FORMAT = ("a Sage RealSet in the variable: RealSet(rel) of a solved relation, else e.g. "
                 "RealSet.open(a, b), RealSet.closed(a, b), "
                 "RealSet.unbounded_below_open(a), RealSet.unbounded_above_closed(a); join pieces with + "
                 "for a union; RealSet() for the empty set, RealSet.real_line() for every real number")

PROPERTY_TEXT = {
    "soundness": "every point of FINAL_ANSWER satisfies the inequalities",
    "completeness": "every real number that satisfies the inequalities is in FINAL_ANSWER",
}


def tier_entries(claim: dict, tier: int) -> list[tuple[str, str, float | None]]:
    table = {
        0: [("soundness", "_iq_t0_sound", None), ("completeness", "_iq_t0_complete", None)],
        2: [("soundness", "_iq_t2_sound", 0), ("completeness", "_iq_t2_complete", 0)],
        3: [("soundness", "_iq_t3_sound", None), ("completeness", "_iq_t3_complete", None)],
        4: [("soundness", "_iq_t4_sound", None), ("completeness", "_iq_t4_complete", None)],
    }
    return table.get(tier, [])


SAGE = SAGE_UNIVARIATE + r'''
_IQ = {}
_IQ_OPS = {_operator.gt: '>', _operator.ge: '>=', _operator.lt: '<', _operator.le: '<=', _operator.ne: '!='}

def _iq_endpoint(v):
    k = _infk(v)
    if k:
        return None
    w = SR(v)
    if w.variables():
        raise _FormatError('the endpoint %s of FINAL_ANSWER is not a number: it contains %s' % (w, ', '.join(map(str, w.variables()))))
    if _undefined(w):
        raise _FormatError('the endpoint %s of FINAL_ANSWER is undefined' % w)
    return w

def _iq_prepare():
    if _DOMAIN != 'real':
        raise _ClaimError('inequality_solution claims must use the real domain, got %r' % _DOMAIN)
    name = _O.get('var')
    if not name:
        vs = list(_CLAIM.get('vars') or [])
        if len(vs) != 1:
            raise _ClaimError('objects.var must name the variable')
        name = vs[0]
    if name not in _V:
        raise _ClaimError('objects.var %r is not listed in vars' % name)
    X = _V[name]
    src = list(_O.get('inequalities') or [])
    if not src:
        raise _ClaimError('objects.inequalities must list at least one inequality')
    rels = []
    for s in src:
        r = _parse(s)
        if isinstance(r, bool) or not (isinstance(r, _Expr) and r.is_relational()):
            raise _ClaimError('%r is not an inequality' % s)
        op = r.operator()
        if op not in _IQ_OPS:
            raise _ClaimError('%r must use <, <=, >, >= or !=' % s)
        f = SR(r.lhs() - r.rhs())
        if set(f.variables()) - set([X]):
            raise _ClaimError('%r contains symbols other than %s' % (s, X))
        rels.append((op, f, s))
    raw = FINAL_ANSWER
    if not isinstance(raw, RealSet):
        raise _FormatError('FINAL_ANSWER must be a RealSet, got %s' % type(raw).__name__)
    ints = []
    for k in range(raw.n_components()):
        iv = raw.get_interval(k)
        ints.append((_iq_endpoint(iv.lower()), bool(iv.lower_closed()), _iq_endpoint(iv.upper()), bool(iv.upper_closed())))
    _IQ.update(X=X, rels=rels, ints=ints)

def _iq_once(key, fn):
    if key not in _IQ:
        try:
            _IQ[key] = ('ok', fn())
        except _NA as ex:
            _IQ[key] = ('na', str(ex))
    st, val = _IQ[key]
    if st == 'na':
        raise _NA(val)
    return val

def _iq_member(side_lo, side_hi, lc, hc):
    if side_lo is None or side_hi is None:
        return None
    ok_lo = side_lo > 0 or (lc and side_lo == 0)
    ok_hi = side_hi < 0 or (hc and side_hi == 0)
    return ok_lo and ok_hi

def _iq_in_set(p, side):
    unknown = False
    for lo, lc, hi, hc in _IQ['ints']:
        s_lo = 1 if lo is None else side(lo, p)
        s_hi = -1 if hi is None else side(hi, p)
        m = _iq_member(s_lo, s_hi, lc, hc)
        if m:
            return True
        if m is None:
            unknown = True
    return None if unknown else False

def _iq_fmt(p):
    try:
        q = QQ(p)
        if q.denominator() > 10**4:
            return '%s = %s (approximately)' % (_IQ['X'], _short(q, 12))
    except Exception:
        pass
    return '%s = %s' % (_IQ['X'], _show(p))

def _iq_report(results, how):
    sound_bad = [r for r in results if r[2] and r[1] is False]
    comp_bad = [r for r in results if r[1] is True and r[2] is False]
    def pick(bad):
        gap = [r for r in bad if not r[3]]
        return (gap or bad)[0]
    if sound_bad:
        p, t, m, crit, why = pick(sound_bad)
        sound = (False, '%s is in FINAL_ANSWER but does not satisfy the inequalities%s (%s)' % (_iq_fmt(p), why, how))
    else:
        sound = (True, 'every tested point of FINAL_ANSWER satisfies the inequalities (%s)' % how)
    if comp_bad:
        p, t, m, crit, why = pick(comp_bad)
        comp = (False, '%s satisfies the inequalities but FINAL_ANSWER does not contain it (%s)' % (_iq_fmt(p), how))
    else:
        comp = (True, 'every tested point that satisfies the inequalities is in FINAL_ANSWER (%s)' % how)
    return {'soundness': sound, 'completeness': comp}

def _iq_emit(res, prop, certain, checker=None):
    ok, detail = res[prop]
    if ok is None:
        _ev(prop, 'undecided', False, detail, checker)
    else:
        _ev(prop, 'pass' if ok else 'fail', certain, detail, checker)

def _iq_side_exact(e, p):
    a = AA(e)
    q = AA(p)
    return (q > a) - (q < a)

def _iq_t0_run():
    X = _IQ['X']
    ends = [e for lo, lc, hi, hc in _IQ['ints'] for e in (lo, hi) if e is not None]
    crit = _uv_critical([f for op, f, s in _IQ['rels']], X, ends)
    results = []
    for p, is_crit in _uv_test_points(crit):
        t, why = _uv_truth_exact(_IQ['rels'], X, p)
        m = _iq_in_set(p, _iq_side_exact)
        results.append((p, t, m, is_crit, why))
    return _iq_report(results, 'exact sign analysis at %d critical points and the gaps between them' % len(crit))

def _iq_t0_sound():
    _iq_emit(_iq_once('t0', _iq_t0_run), 'soundness', True)

def _iq_t0_complete():
    _iq_emit(_iq_once('t0', _iq_t0_run), 'completeness', True)

def _iq_sympy_set():
    import sympy as _sy
    xs = _IQ['X']._sympy_()
    S = _sy.S.Reals
    for op, f, s in _IQ['rels']:
        rel = {_operator.gt: f > 0, _operator.ge: f >= 0, _operator.lt: f < 0, _operator.le: f <= 0}.get(op)
        if rel is None:
            sol = _sy.Complement(_sy.S.Reals, _sy.solveset(_sy.Eq(f._sympy_(), 0), xs, _sy.S.Reals))
        else:
            sol = _sy.solvers.inequalities.solve_univariate_inequality(rel._sympy_(), xs, relational=False)
        S = _sy.Intersection(S, sol)
    if isinstance(S, (_sy.ConditionSet, _sy.ImageSet)):
        raise _NA('sympy returned an unevaluated set')
    return S

def _iq_side_ball(e, p):
    try:
        return _iq_side_exact(e, p)
    except Exception:
        pass
    b = _ball(SR(e) - SR(p)).real()
    if b.is_zero():
        return 0
    if b > 0:
        return -1
    if b < 0:
        return 1
    return None

def _iq_num(v):
    return _cnum(v).real()

def _iq_gap_points(marks):
    marks = sorted(marks)
    uniq = []
    for m in marks:
        if not uniq or abs(m - uniq[-1]) > 1e-30 * max(1, abs(m)):
            uniq.append(m)
    if not uniq:
        return [QQ(0)]
    out = [QQ(uniq[0].floor()) - 1, QQ(uniq[-1].ceil()) + 1]
    for a, b in zip(uniq, uniq[1:]):
        out.append(QQ((a + b) / 2))
    return out

def _iq_t2_run():
    import sympy as _sy
    if 'sympy' not in _BACKENDS:
        raise _NA('sympy is not among the configured backends')
    ok, S = _guard(float(_CFG['check_timeout']), _iq_sympy_set)
    if not ok:
        raise _NA('sympy failed: %s' % S)
    marks = []
    for b in list(S.boundary):
        try:
            marks.append(_iq_num(SR(b._sage_())))
        except Exception:
            raise _NA('sympy boundary point %s is not a finite number' % b)
    for lo, lc, hi, hc in _IQ['ints']:
        for e in (lo, hi):
            if e is not None:
                marks.append(_iq_num(e))
    results = []
    for p in _iq_gap_points(marks):
        c = S.contains(_sy.Rational(int(p.numerator()), int(p.denominator())))
        if c not in (_sy.true, _sy.false):
            continue
        m = _iq_in_set(p, _iq_side_ball)
        if m is None:
            continue
        results.append((p, bool(c == _sy.true), m, False, ''))
    if not results:
        raise _NA('no comparison point could be decided')
    return _iq_report(results, 'sympy solve_univariate_inequality, compared at %d points between the endpoints' % len(results))

def _iq_t2(prop):
    if 'sympy' in _BACKENDS:
        try:
            res = _iq_once('t2', _iq_t2_run)
        except _NA as ex:
            _ev(prop, 'undecided', False, 'not applicable: %s' % ex, 'multibackend.sympy')
            return
        _iq_emit(res, prop, False, 'multibackend.sympy')

def _iq_t2_sound():
    _iq_t2('soundness')

def _iq_t2_complete():
    _iq_t2('completeness')

def _iq_probe_points(tag, count):
    X = _IQ['X']
    pts = [(p[X], False) for p in _points(tag, [X], count, domain='real')]
    pts += [(QQ(k), False) for k in (-1000, -10, 0, 10, 1000)]
    for lo, lc, hi, hc in _IQ['ints']:
        for e in (lo, hi):
            if e is None:
                continue
            pts.append((e, True))
            m = _iq_num(e)
            for d in (QQ(1) / 10**3, QQ(1) / 10**7):
                step = d * max(1, QQ(abs(m).ceil()))
                q = QQ(RealField(200)(m))
                pts += [(q - step, False), (q + step, False)]
    return pts

def _iq_t3_run():
    results = []
    for p, is_end in _iq_probe_points('iq-t3', int(_CFG.get('interval_points', 8))):
        t, why = _uv_truth_ball(_IQ['rels'], {_IQ['X']: SR(p)})
        if t is None:
            continue
        m = _iq_in_set(SR(p), _iq_side_ball)
        if m is None:
            continue
        results.append((p, t, m, is_end, why))
    if not results:
        raise _NA('no point could be decided with ball arithmetic')
    return _iq_report(results, 'rigorous ball arithmetic at %d points' % len(results))

def _iq_t3(prop):
    res = _iq_once('t3', _iq_t3_run)
    ok, detail = res[prop]
    if ok is False:
        _ev(prop, 'fail', True, detail)
    else:
        _ev(prop, 'undecided', False, 'no counterexample: %s' % detail)

def _iq_t3_sound():
    _iq_t3('soundness')

def _iq_t3_complete():
    _iq_t3('completeness')

def _iq_side_num(e, p):
    try:
        return _iq_side_exact(e, p)
    except Exception:
        pass
    d = _iq_num(SR(p) - SR(e))
    if abs(d) < 1e-45:
        return 0 if SR(p - e).is_trivial_zero() else None
    return 1 if d > 0 else -1

def _iq_root_points():
    starts = max(10, int(_CFG.get('root_starts', 60)) // 2)
    roots = _uv_num_roots([f for op, f, s in _IQ['rels']], _IQ['X'], 'iq-t4-roots', starts)
    out = []
    for r in roots:
        step = QQ(1) / 10**6 * max(1, QQ(int(abs(r)) + 1))
        q = QQ(RealField(200)(r))
        out += [(q - step, False), (q + step, False)]
    return out

def _iq_t4_run():
    pts = _iq_probe_points('iq-t4', int(_CFG.get('numeric_points', 20)))
    pts += _iq_root_points()
    results = []
    for p, is_end in pts:
        t, why = _uv_truth_num(_IQ['rels'], {_IQ['X']: SR(p)})
        if t is None:
            continue
        m = _iq_in_set(SR(p), _iq_side_num)
        if m is None:
            continue
        results.append((p, t, m, is_end, why))
    if len(results) < 5:
        raise _NA('only %d points could be evaluated' % len(results))
    return _iq_report(results, '200-bit evaluation at %d seeded points, endpoints and sign changes' % len(results))

def _iq_t4(prop):
    _iq_emit(_iq_once('t4', _iq_t4_run), prop, False)

def _iq_t4_sound():
    _iq_t4('soundness')

def _iq_t4_complete():
    _iq_t4('completeness')
'''
