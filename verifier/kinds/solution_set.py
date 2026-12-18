from __future__ import annotations

REQUIRED = ("soundness", "completeness")
FORMAT_FN = "_ss_prepare"

ANSWER_FORMAT = ("a list of all solutions: values like [2, 3] for one unknown, tuples like [(2, 1)] for several "
                 "unknowns, or the output of solve(); [] when there are none")

PROPERTY_TEXT = {
    "soundness": "every listed solution satisfies the equations and lies in the domain",
    "completeness": "no solution in the domain is missing from FINAL_ANSWER",
}


def tier_entries(claim: dict, tier: int) -> list[tuple[str, str, float | None]]:
    table = {
        0: [("soundness", "_ss_t0_sound", None), ("completeness", "_ss_t0_complete", None)],
        1: [("soundness", "_ss_t1_sound", None), ("completeness", "_ss_t1_complete", None)],
        2: [("completeness", "_ss_t2_complete", 0)],
        3: [("soundness", "_ss_t3_sound", None)],
        4: [("soundness", "_ss_t4_sound", None), ("completeness", "_ss_t4_complete", None)],
    }
    return table.get(tier, [])


SAGE = r'''
_SS = {}

def _ss_isrel(t):
    return isinstance(t, _Expr) and t.is_relational()

def _ss_from_rels(rels, unk):
    d = {}
    for r in rels:
        if r.operator() is not _operator.eq:
            raise _FormatError('solutions must be written with ==, got %s' % r)
        if r.lhs() not in unk:
            raise _FormatError('the left side of %s is not one of the unknowns %s' % (r, ', '.join(map(str, unk))))
        d[r.lhs()] = r.rhs()
    if set(d) != set(unk):
        raise _FormatError('solution %s does not assign every unknown %s' % (list(rels), ', '.join(map(str, unk))))
    return [SR(d[u]) for u in unk]

def _ss_one(item, unk):
    n = len(unk)
    if isinstance(item, dict):
        d = {}
        for k, w in item.items():
            d[SR.var(k) if isinstance(k, str) else SR(k)] = w
        if set(d) != set(unk):
            raise _FormatError('solution %s must assign exactly the unknowns %s' % (item, ', '.join(map(str, unk))))
        vals = [SR(d[u]) for u in unk]
    elif _ss_isrel(item):
        vals = _ss_from_rels([item], unk)
    elif isinstance(item, (list, tuple, _Vector)):
        items = list(item)
        if items and all(_ss_isrel(t) for t in items):
            vals = _ss_from_rels(items, unk)
        elif len(items) == n:
            vals = [SR(t) for t in items]
        else:
            raise _FormatError('solution %s has %d entries but there are %d unknowns' % (item, len(items), n))
    else:
        if n != 1:
            raise _FormatError('with %d unknowns each solution must be a tuple, list or dict, got %s' % (n, item))
        vals = [SR(item)]
    for w in vals:
        if _ss_isrel(w):
            raise _FormatError('solution entry %s is a relation, expected a value' % w)
        if w.variables():
            raise _FormatError('solution value %s is not closed-form: it contains %s' % (w, ', '.join(map(str, w.variables()))))
        if _infk(w) or _undefined(w):
            raise _FormatError('solution value %s is not a finite number' % w)
    return tuple(vals)

def _ss_same_value(a, b):
    try:
        return _qqbar(a) == _qqbar(b)
    except Exception:
        pass
    d = SR(a - b)
    if d.is_trivial_zero():
        return True
    ok, how = _simp_zero(d)
    return ok

def _ss_fmt(sol):
    unk = _SS['unk']
    if len(unk) == 1:
        return '%s = %s' % (unk[0], sol[0])
    return '(%s) = (%s)' % (', '.join(map(str, unk)), ', '.join(map(str, sol)))

def _ss_prepare():
    names = list(_O.get('unknowns') or [])
    if not names:
        raise _ClaimError('objects.unknowns must list the unknowns')
    unk = [_V[n] for n in names]
    src = list(_O.get('equations') or [])
    if not src:
        raise _ClaimError('objects.equations must list at least one equation')
    eqs = []
    for s in src:
        r = _parse(s)
        if isinstance(r, bool):
            raise _ClaimError('equation %r evaluates to a constant truth value' % s)
        r = SR(r)
        if r.is_relational():
            if r.operator() is not _operator.eq:
                raise _ClaimError('equations must use ==, got %r' % s)
            r = r.lhs() - r.rhs()
        if set(r.variables()) - set(unk):
            raise _ClaimError('equation %r contains symbols that are not unknowns' % s)
        eqs.append(SR(r))
    dens = []
    for F in eqs:
        _denoms(F, dens)
    _SS.update(unk=unk, eqs=eqs, src=src, dens=dens)
    raw = FINAL_ANSWER
    if raw is None or isinstance(raw, (str, bytes, dict, _Expr)) or not isinstance(raw, (list, tuple, set, frozenset, _Vector)):
        raise _FormatError('FINAL_ANSWER must be a list of solutions, got %s' % type(raw).__name__)
    items = list(raw)
    if isinstance(raw, (set, frozenset)):
        items = sorted(items, key=str)
    elif len(unk) > 1 and len(items) == len(unk) and not any(
            isinstance(t, (list, tuple, dict, _Vector)) or _ss_isrel(t) for t in items):
        # scalars are no solution when there are several unknowns, so n values for n unknowns read as one solution
        items = [tuple(items)]
    if len(items) > 200:
        raise _FormatError('FINAL_ANSWER lists more than 200 solutions')
    sols = []
    for it in items:
        s = _ss_one(it, unk)
        if not any(all(_ss_same_value(a, b) for a, b in zip(s, t)) for t in sols):
            sols.append(s)
    _SS['sols'] = sols
    _SS['cert'] = CERTIFICATE

def _ss_domain_exact(w):
    if _DOMAIN == 'complex':
        return True, ''
    try:
        q = _qqbar(w)
    except Exception:
        q = None
    if q is not None:
        if q.imag() != 0:
            return False, '%s is not real' % w
        if _DOMAIN == 'real':
            return True, ''
        a = AA(q)
        rational = a.minpoly().degree() == 1
        if _DOMAIN == 'rational':
            return rational, '%s is not rational' % w
        return rational and QQ(a).denominator() == 1, '%s is not an integer' % w
    b = _ball(w)
    if not b.imag().contains_zero():
        return False, '%s is not real (imaginary part %s)' % (w, _ball_str(b.imag()))
    if _DOMAIN == 'integer':
        re_ = b.real()
        if re_.rad() < 0.25 and not any((re_ - k).contains_zero() for k in (re_.mid().floor(), re_.mid().ceil())):
            return False, '%s is not an integer' % w
    return None, ''

def _ss_t0_sound():
    sols, unk = _SS['sols'], _SS['unk']
    if not sols:
        _ev('soundness', 'pass', True, 'FINAL_ANSWER is empty, so it lists no wrong solution')
        return
    open_ = 0
    for s in sols:
        dom = [_ss_domain_exact(w) for w in s]
        for ok, msg in dom:
            if ok is False:
                _ev('soundness', 'fail', True, '%s is outside the %s domain: %s' % (_ss_fmt(s), _DOMAIN, msg))
                return
        if any(ok is None for ok, _m in dom):
            open_ += 1
            continue
        sub = dict(zip(unk, s))
        try:
            for D in _SS['dens']:
                if _qqbar(D.subs(sub)) == 0:
                    _ev('soundness', 'fail', True, '%s makes the denominator %s zero' % (_ss_fmt(s), D))
                    return
            for i, F in enumerate(_SS['eqs']):
                r = _qqbar(F.subs(sub))
                if r != 0:
                    _ev('soundness', 'fail', True, '%s does not satisfy %s: residual %s' % (_ss_fmt(s), _SS['src'][i], _show(r)))
                    return
        except (ValueError, ZeroDivisionError) as ex:
            if 'division by zero' in str(ex):
                _ev('soundness', 'fail', True, '%s makes a denominator zero' % _ss_fmt(s))
                return
            open_ += 1
        except Exception:
            open_ += 1
    if open_:
        raise _NA('%d of %d solutions are not algebraic numbers' % (open_, len(sols)))
    _ev('soundness', 'pass', True, 'all %d listed solutions satisfy every equation (exact arithmetic over QQbar)' % len(sols))

def _ss_claimed_exact():
    out = []
    for s in _SS['sols']:
        try:
            out.append(tuple(_qqbar(w) for w in s))
        except Exception:
            raise _NA('a listed solution is not an algebraic number')
    return out

def _ss_domain_ring():
    return {'complex': QQbar, 'real': AA, 'rational': QQ, 'integer': QQ}[_DOMAIN]

def _ss_in_domain(pt):
    for w in pt:
        w = QQbar(w)
        if _DOMAIN != 'complex' and w.imag() != 0:
            return False
        if _DOMAIN in ('rational', 'integer'):
            a = AA(w)
            if a.minpoly().degree() != 1:
                return False
            if _DOMAIN == 'integer' and QQ(a).denominator() != 1:
                return False
    return True

def _ss_assumed(pt):
    # A point is dropped only when a claim assumption provably fails there; an undecided assumption keeps it.
    sub = dict(zip(_SS['unk'], pt))
    for a in _ASSUME:
        try:
            if not a.is_relational():
                continue
            d = SR(a.lhs() - a.rhs()).subs(sub)
            try:
                sgn = AA(_qqbar(d)).sign()
            except Exception:
                r = _ball(d).real()
                if r.contains_zero():
                    continue
                sgn = 1 if r > 0 else -1
        except Exception:
            continue
        if not a.operator()(sgn, 0):
            return False
    return True

def _ss_compare(ref, claimed, extra=''):
    ref = [r for r in ref if _ss_assumed(r)]
    missing = [r for r in ref if not any(all(QQbar(a) == QQbar(b) for a, b in zip(r, c)) for c in claimed)]
    if missing:
        _ev('completeness', 'fail', True, 'FINAL_ANSWER lists %d of the %d distinct solutions in the %s domain%s' % (len(ref) - len(missing), len(ref), _DOMAIN, extra))
    else:
        _ev('completeness', 'pass', True, 'all %d solutions in the %s domain are listed%s' % (len(ref), _DOMAIN, extra))

def _ss_polys():
    unk = _SS['unk']
    R = PolynomialRing(QQ, [str(u) for u in unk])
    Fr = R.fraction_field()
    try:
        nums = [Fr(F).numerator() for F in _SS['eqs']]
        dens = [Fr(D).numerator() for D in _SS['dens']]
    except Exception:
        raise _NA('the equations are not rational over QQ')
    return R, nums, dens

def _ss_t0_complete():
    R, nums, dens = _ss_polys()
    claimed = _ss_claimed_exact()
    if R.ngens() == 1:
        g = R(0)
        for p in nums:
            g = gcd(g, p)
        if g == 0:
            _ev('completeness', 'fail', True, 'every value of %s satisfies the equations, so the solution set is infinite' % R.gen())
            return
        if g.degree() > 60:
            raise _NA('degree %d is too high for exact root isolation' % g.degree())
        roots = g.roots(_ss_domain_ring())
        if _DOMAIN == 'integer':
            roots = [(r, m) for r, m in roots if QQ(r).denominator() == 1]
        ref = [((r,), m) for r, m in roots if all(D(r) != 0 for D in dens)]
        extra = ''
        if _DOMAIN == 'complex':
            got = sum(m for (r,), m in ref if any(QQbar(r) == c[0] for c in claimed))
            extra = '; counted with multiplicity they cover %d of %d (polynomial degree %d)' % (got, sum(m for _r, m in ref), g.degree())
        _ss_compare([r for r, _m in ref], claimed, extra + ' (exact root isolation)')
        return
    I = R.ideal(nums)
    d = I.dimension()
    if d == -1:
        ref = []
    elif d == 0:
        gens = R.gens()
        ref = []
        for pt in I.variety(QQbar):
            t = tuple(QQbar(pt[g_]) for g_ in gens)
            if _ss_in_domain(t) and all(D(*t) != 0 for D in dens):
                ref.append(t)
    elif _DOMAIN == 'complex':
        _ev('completeness', 'fail', True, 'the complex solution set is infinite (the ideal has dimension %d)' % d)
        return
    else:
        raise _NA('the ideal has positive dimension %d' % d)
    _ss_compare(ref, claimed, ' (exact Groebner basis and variety)')

def _ss_t1_sound():
    sols, unk = _SS['sols'], _SS['unk']
    if not sols:
        _ev('soundness', 'pass', True, 'FINAL_ANSWER is empty')
        return
    for s in sols:
        for w in s:
            ok, _m = _ss_domain_exact(w)
            if ok is None and _DOMAIN == 'real':
                good, _h = _simp_zero(imag_part(w))
                ok = True if good else None
            if not ok:
                raise _NA('could not prove that %s lies in the %s domain' % (w, _DOMAIN))
        sub = dict(zip(unk, s))
        for D in _SS['dens']:
            if _ball(D.subs(sub)).contains_zero():
                raise _NA('could not prove the denominator %s is nonzero at %s' % (D, _ss_fmt(s)))
        for i, F in enumerate(_SS['eqs']):
            good, how = _simp_zero(F.subs(sub))
            if not good:
                raise _NA('could not simplify the residual of %s at %s to 0' % (_SS['src'][i], _ss_fmt(s)))
    _ev('soundness', 'pass', True, 'every residual simplifies to 0 and every solution lies in the %s domain' % _DOMAIN)

def _ss_t1_complete():
    cert = _SS['cert']
    if cert is None:
        raise _NA('no CERTIFICATE (factorisation) given')
    unk = _SS['unk']
    if len(unk) != 1 or len(_SS['eqs']) != 1:
        raise _NA('factorisation certificates are supported for one equation in one unknown')
    R, nums, dens = _ss_polys()
    x = unk[0]
    P = PolynomialRing(QQbar, str(x))
    try:
        if hasattr(cert, 'unit') and hasattr(cert, 'value'):
            factors = [(SR(f), int(m)) for f, m in cert]
        elif isinstance(cert, (list, tuple)):
            factors = [(SR(f), 1) for f in cert]
        else:
            factors = [(SR(cert), 1)]
        polys = [(P(SR(f).polynomial(QQbar)), m) for f, m in factors]
    except Exception as ex:
        raise _NA('CERTIFICATE is not a list of polynomial factors in %s: %s' % (x, ex))
    prod = P(1)
    for p, m in polys:
        prod *= p ** m
    g = P(nums[0].change_ring(QQbar))
    if prod.degree() != g.degree() or prod * g.leading_coefficient() != g * prod.leading_coefficient():
        raise _NA('CERTIFICATE does not multiply back to the numerator of the equation')
    ref = []
    for p, m in polys:
        if p.degree() == 0:
            continue
        if p.degree() == 1:
            r = -p[0] / p[1]
            if _ss_in_domain((r,)) and all(QQbar(D(r)) != 0 for D in dens):
                ref.append((r,))
            continue
        if _DOMAIN == 'real' and p.degree() == 2 and all(c.imag() == 0 for c in p.list()):
            a, b, c = [AA(t) for t in reversed(p.list())]
            if b * b - 4 * a * c < 0:
                continue
        if _DOMAIN in ('rational', 'integer') and all(c in QQ for c in p.list()):
            if p.change_ring(QQ).is_irreducible():
                continue
        raise _NA('certificate factor %s is not linear and not shown to have no roots in the %s domain' % (p, _DOMAIN))
    _ss_compare(ref, _ss_claimed_exact(), ' (checked against the CERTIFICATE factorisation)')

def _ss_bk_solve(b):
    unk, eqs = _SS['unk'], _SS['eqs']
    rels = [F == 0 for F in eqs]
    if len(unk) == 1 and len(rels) == 1:
        return solve(rels[0], unk[0], algorithm=b)
    return solve(rels, unk, algorithm=b)

def _ss_bk_points(res):
    unk = _SS['unk']
    if not isinstance(res, (list, tuple)):
        return 'set', None
    out = []
    for item in res:
        try:
            if isinstance(item, (list, tuple)) and item and all(_ss_isrel(t) for t in item):
                vals = _ss_from_rels(list(item), unk)
            elif _ss_isrel(item):
                vals = _ss_from_rels([item], unk)
            elif isinstance(item, (list, tuple)):
                vals = [SR(t) for t in item]
            elif len(unk) == 1:
                vals = [SR(item)]
            else:
                return 'unparsed', None
        except _FormatError:
            return 'unparsed', None
        if any(w.variables() for w in vals):
            return 'parametric', None
        out.append(vals)
    return 'list', out

def _ss_numeric_ok(vals, tol=1e-20):
    unk = _SS['unk']
    sub = dict(zip(unk, vals))
    try:
        z = [_cnum(w) for w in vals]
        for D in _SS['dens']:
            if abs(_cnum(D.subs(sub))) < 1e-30:
                return None
        for F in _SS['eqs']:
            if abs(_cnum(F.subs(sub))) > tol * max([1] + [abs(t) for t in z]):
                return None
    except Exception:
        return None
    if _DOMAIN != 'complex' and any(abs(t.imag()) > 1e-25 * max(1, abs(t)) for t in z):
        return None
    if _DOMAIN in ('rational', 'integer'):
        try:
            if not _ss_in_domain(tuple(_qqbar(w) for w in vals)):
                return None
        except Exception:
            return None
    return z

def _ss_claimed_numeric():
    out = []
    for s in _SS['sols']:
        try:
            out.append([_cnum(w) for w in s])
        except Exception:
            pass
    return out

def _ss_close(a, b, rel):
    return all(abs(x - y) <= rel * max(1, abs(x)) for x, y in zip(a, b))

def _ss_t2_complete():
    claimed = _ss_claimed_numeric()
    per = float(_CFG['check_timeout'])
    for b in _BACKENDS:
        name = 'multibackend.' + b
        ok, res = _guard(per, _ss_bk_solve, b)
        if not ok:
            _ev('completeness', 'undecided', False, '%s unavailable or failed: %s' % (b, res), name)
            continue
        kind, pts = _ss_bk_points(res)
        if kind == 'set' or kind == 'parametric':
            if _DOMAIN == 'complex':
                _ev('completeness', 'fail', False, '%s reports an infinite family of solutions' % b, name)
            else:
                _ev('completeness', 'undecided', False, '%s returned a solution family it cannot enumerate in the %s domain' % (b, _DOMAIN), name)
            continue
        if kind != 'list':
            _ev('completeness', 'undecided', False, '%s returned a result that could not be parsed' % b, name)
            continue
        found = [z for z in (_ss_numeric_ok(p) for p in pts) if z is not None and _ss_assumed(z)]
        missing = [z for z in found if not any(_ss_close(z, c, 1e-20) for c in claimed)]
        if missing:
            _ev('completeness', 'fail', False, '%s finds %d solution(s) in the %s domain that FINAL_ANSWER does not list' % (b, len(missing), _DOMAIN), name)
        else:
            _ev('completeness', 'pass', False, 'all %d solutions %s finds in the %s domain are listed' % (len(found), b, _DOMAIN), name)

def _ss_t3_sound():
    sols, unk = _SS['sols'], _SS['unk']
    used = 0
    for s in sols:
        if _DOMAIN != 'complex':
            for w in s:
                try:
                    bw = _ball(w)
                except Exception:
                    continue
                if not bw.imag().contains_zero():
                    _ev('soundness', 'fail', True, '%s is not real: the imaginary part lies in %s' % (_ss_fmt(s), _ball_str(bw.imag())))
                    return
        sub = dict(zip(unk, s))
        for i, F in enumerate(_SS['eqs']):
            try:
                b = _ball(F.subs(sub))
            except (ValueError, ZeroDivisionError) as ex:
                if 'division by zero' in str(ex):
                    _ev('soundness', 'fail', True, '%s makes a denominator zero' % _ss_fmt(s))
                    return
                continue
            except Exception:
                continue
            used += 1
            if not b.contains_zero():
                _ev('soundness', 'fail', True, '%s does not satisfy %s: residual %s' % (_ss_fmt(s), _SS['src'][i], _ball_str(b)))
                return
    if sols and not used:
        raise _NA('no residual could be enclosed')
    _ev('soundness', 'undecided', False, 'every residual enclosure contains 0')

def _ss_t4_sound():
    sols, unk = _SS['sols'], _SS['unk']
    if not sols:
        _ev('soundness', 'pass', False, 'FINAL_ANSWER is empty')
        return
    for s in sols:
        sub = dict(zip(unk, s))
        z = [_cnum(w) for w in s]
        scale = max([1] + [abs(t) for t in z])
        for i, F in enumerate(_SS['eqs']):
            r = abs(_cnum(F.subs(sub)))
            if r > 1e-8 * scale:
                _ev('soundness', 'fail', False, '%s does not satisfy %s: residual about %s' % (_ss_fmt(s), _SS['src'][i], _short(r)))
                return
            if r > 1e-25 * scale:
                raise _NA('residual %s at %s is too close to call' % (_short(r), _ss_fmt(s)))
    _ev('soundness', 'pass', False, 'every residual is below 1e-25 (200-bit evaluation)')

def _ss_t4_complete():
    unk, eqs, dens = _SS['unk'], _SS['eqs'], _SS['dens']
    n = len(unk)
    if _DOMAIN == 'rational':
        raise _NA('numeric search cannot decide rationality')
    if _DOMAIN == 'integer':
        B = {1: 200, 2: 30, 3: 8}.get(n)
        if B is None:
            raise _NA('too many unknowns for integer enumeration')
        import itertools as _it
        found = []
        for t in _it.product(range(-B, B + 1), repeat=n):
            sub = dict(zip(unk, [ZZ(k) for k in t]))
            try:
                if any(D.subs(sub) == 0 for D in dens):
                    continue
                if all(F.subs(sub) == 0 for F in eqs):
                    found.append(tuple(QQbar(k) for k in t))
            except Exception:
                continue
        claimed = _ss_claimed_exact()
        miss = [p for p in found if p not in claimed]
        if miss:
            _ev('completeness', 'fail', False, 'enumerating integer points with |coordinates| <= %d finds %d solution(s) FINAL_ANSWER does not list' % (B, len(miss)))
        else:
            _ev('completeness', 'pass', False, 'every integer solution with |coordinates| <= %d is listed (%d found)' % (B, len(found)))
        return
    if len(eqs) < n:
        raise _NA('fewer equations than unknowns')
    fcs = [fast_callable(F, vars=unk, domain=CDF) for F in eqs]
    dfs = [fast_callable(D, vars=unk, domain=CDF) for D in dens]
    sq = fcs[:n]
    def g(*z):
        args = [CDF(complex(t)) for t in z]
        vals = [complex(f(*args)) for f in sq]
        return vals[0] if n == 1 else vals
    rng = _rng('t4-complete')
    starts = int(_CFG.get('root_starts', 60))
    roots = []
    for _k in range(starts):
        if _DOMAIN == 'complex':
            z0 = [_mp.mpc(rng.uniform(-10, 10), rng.uniform(-10, 10)) for _u in unk]
        else:
            z0 = [_mp.mpf(rng.uniform(-10, 10)) for _u in unk]
        try:
            r = _mp.findroot(g, z0[0] if n == 1 else tuple(z0))
        except Exception:
            continue
        r = [complex(r)] if n == 1 else [complex(t) for t in (r if isinstance(r, (list, tuple)) else list(r))]
        args = [CDF(t) for t in r]
        try:
            if any(abs(complex(f(*args))) > 1e-9 for f in fcs):
                continue
            if any(abs(complex(d(*args))) < 1e-6 for d in dfs):
                continue
        except Exception:
            continue
        if _DOMAIN != 'complex':
            if any(abs(t.imag) > 1e-9 for t in r):
                continue
            r = [complex(t.real, 0) for t in r]
        if not any(all(abs(a - b) <= 1e-7 * max(1, abs(a)) for a, b in zip(r, q)) for q in roots):
            roots.append(r)
    claimed = [[complex(t) for t in c] for c in _ss_claimed_numeric()]
    miss = [r for r in roots if _ss_assumed(r) and not any(all(abs(a - b) <= 1e-6 * max(1, abs(a)) for a, b in zip(r, c)) for c in claimed)]
    if miss:
        _ev('completeness', 'fail', False, 'a seeded numerical root search (%d starts) finds %d solution(s) in the %s domain that FINAL_ANSWER does not list' % (starts, len(miss), _DOMAIN))
    else:
        _ev('completeness', 'pass', False, 'a seeded numerical root search (%d starts in [-10, 10]) finds %d distinct solution(s), all listed' % (starts, len(roots)))
'''
