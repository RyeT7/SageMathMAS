from __future__ import annotations

SAGE_UNIVARIATE = r'''
from sage.symbolic.operators import add_vararg as _add_vararg, mul_vararg as _mul_vararg
_UV_MAX_ABS = 5
_UV_MAX_DEGREE = 40

def _uv_holds(op, sgn):
    if op is _operator.gt:
        return sgn > 0
    if op is _operator.ge:
        return sgn >= 0
    if op is _operator.lt:
        return sgn < 0
    if op is _operator.le:
        return sgn <= 0
    if op is _operator.eq:
        return sgn == 0
    return sgn != 0

def _uv_abs_terms(ex, X, acc):
    ex = SR(ex)
    if ex.operator() is abs_symbolic and ex.has(X):
        if str(ex) not in [str(t) for t in acc]:
            acc.append(ex)
    for o in ex.operands():
        _uv_abs_terms(o, X, acc)
    return acc

def _uv_branch(ex, X, terms, signs):
    m = {t: s * t.operands()[0] for t, s in zip(terms, signs)}
    for _k in range(len(terms) + 1):
        if not _uv_abs_terms(ex, X, []):
            return ex
        ex = SR(ex).subs(m)
    if _uv_abs_terms(ex, X, []):
        raise _NA('could not remove the nested abs() terms')
    return ex

def _uv_branches(ex, X):
    terms = _uv_abs_terms(ex, X, [])
    if len(terms) > _UV_MAX_ABS:
        raise _NA('more than %d abs() terms' % _UV_MAX_ABS)
    out = []
    for k in range(2 ** len(terms)):
        signs = [1 if (k >> i) & 1 else -1 for i in range(len(terms))]
        out.append(_uv_branch(ex, X, terms, signs))
    return out

def _uv_real_roots(ex):
    ex = SR(ex)
    out = []
    for part in (ex.numerator(), ex.denominator()):
        try:
            p = part.polynomial(AA)
        except Exception:
            raise _NA('%s is not a rational function with algebraic coefficients' % ex)
        if p.degree() > _UV_MAX_DEGREE:
            raise _NA('degree %d is too high for exact root isolation' % p.degree())
        if p != 0:
            out += p.roots(AA, multiplicities=False)
    return out

def _uv_aa(ex, X, p):
    ex = SR(ex)
    if not ex.has(X):
        try:
            return AA(ex)
        except Exception:
            raise _NA('%s is not an algebraic number' % ex)
    if ex.is_symbol():
        return p
    op = ex.operator()
    args = ex.operands()
    if op is _operator.pow:
        k = args[1]
        if not (k.is_numeric() and k in ZZ):
            raise _NA('%s has a non-integer exponent' % ex)
        b = _uv_aa(args[0], X, p)
        if ZZ(k) < 0 and b == 0:
            raise ZeroDivisionError()
        return b ** ZZ(k)
    if op is abs_symbolic:
        return abs(_uv_aa(args[0], X, p))
    vals = [_uv_aa(a, X, p) for a in args]
    if op is _add_vararg:
        return sum(vals, AA(0))
    if op is _mul_vararg:
        out = AA(1)
        for v in vals:
            out *= v
        return out
    raise _NA('%s is outside the exact class (rational functions with abs)' % ex)

def _uv_critical(exprs, X, extra=()):
    exprs = list(exprs)
    terms_all = []
    for f in exprs:
        _uv_abs_terms(f, X, terms_all)
    if len(terms_all) > _UV_MAX_ABS:
        raise _NA('more than %d abs() terms' % _UV_MAX_ABS)
    exprs += [t.operands()[0] for t in terms_all]
    crit = []
    for ex in exprs:
        for b in _uv_branches(ex, X):
            crit += _uv_real_roots(b)
    for e in extra:
        try:
            crit.append(AA(e))
        except Exception:
            raise _NA('%s is not an algebraic number' % e)
    return sorted(set(crit))

def _uv_test_points(crit):
    pts = [(c, True) for c in crit]
    if crit:
        pts += [((a + b) / 2, False) for a, b in zip(crit, crit[1:])]
        pts += [(crit[0] - 1, False), (crit[-1] + 1, False)]
    else:
        pts = [(AA(0), False)]
    return pts

def _uv_truth_exact(rels, X, p):
    for op, f, s in rels:
        try:
            v = _uv_aa(f, X, p)
        except ZeroDivisionError:
            return False, ' (it is outside the domain: a denominator is 0)'
        if not _uv_holds(op, (v > 0) - (v < 0)):
            return False, ''
    return True, ''

def _uv_sgn_ball(b):
    r = b.real()
    if r.is_zero():
        return 0
    if r > 0:
        return 1
    if r < 0:
        return -1
    return None

def _uv_truth_ball(rels, sub):
    unknown = False
    for op, f, s in rels:
        try:
            v = SR(f).subs(sub)
        except (ValueError, ZeroDivisionError) as ex:
            if 'division by zero' in str(ex) or isinstance(ex, ZeroDivisionError):
                return False, ' (it is outside the domain: a denominator is 0)'
            unknown = True
            continue
        try:
            b = _ball(v)
        except Exception:
            unknown = True
            continue
        if not b.imag().contains_zero():
            return False, ' (it is outside the real domain of the expression)'
        if not b.imag().is_zero():
            unknown = True
            continue
        sg = _uv_sgn_ball(b)
        if sg is None:
            unknown = True
            continue
        if not _uv_holds(op, sg):
            return False, ''
    return (None, '') if unknown else (True, '')

def _uv_truth_num(rels, sub):
    for op, f, s in rels:
        try:
            ex = SR(f).subs(sub)
        except (ValueError, ZeroDivisionError):
            return False, ' (it is outside the domain: a denominator is 0)'
        if ex.is_trivial_zero():
            sg = 0
        else:
            try:
                z = _cnum(ex)
            except Exception:
                return None, ''
            if abs(z.imag()) > 1e-30 * max(1, abs(z)):
                return False, ' (it is outside the real domain of the expression)'
            if abs(z.real()) < 1e-45:
                return None, ''
            sg = 1 if z.real() > 0 else -1
        if not _uv_holds(op, sg):
            return False, ''
    return True, ''

def _uv_num_roots(exprs, X, tag, starts):
    rng = _rng(tag)
    roots = []
    for f in exprs:
        try:
            g = fast_callable(SR(f), vars=[X], domain=RDF)
        except Exception:
            continue
        def h(t, g=g):
            return float(g(float(t)))
        for _k in range(starts):
            try:
                r = float(_mp.findroot(h, _mp.mpf(rng.uniform(-10, 10))))
            except Exception:
                continue
            if not (r == r) or abs(r) > 1e6:
                continue
            try:
                hr = h(r)
            except Exception:
                continue
            if not (hr == hr) or abs(hr) > 1e-9:
                continue
            if not any(abs(r - q) <= 1e-9 * max(1, abs(r)) for q in roots):
                roots.append(r)
    return roots
'''
