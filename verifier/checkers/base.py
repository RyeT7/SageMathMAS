from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class Checker(Protocol):
    name: str
    tier: int

    def applies(self, claim: dict) -> bool: ...

    def sage_code(self, claim: dict) -> str: ...


class TierChecker:
    name = ""
    tier = 0

    def _entries(self, claim: dict) -> list[tuple[str, str, float | None]]:
        from ..kinds import get_kind
        kind = get_kind(claim.get("kind"))
        if kind is None:
            return []
        return kind.tier_entries(claim, self.tier)

    def applies(self, claim: dict) -> bool:
        return bool(self._entries(claim))

    def sage_code(self, claim: dict) -> str:
        lines = []
        for prop, fn, timeout in self._entries(claim):
            t = "None" if timeout is None else repr(float(timeout))
            lines.append(f"_run_check({self.name!r}, {self.tier}, {prop!r}, {fn}, {t})")
        return "\n".join(lines) + ("\n" if lines else "")


SAGE_PRELUDE = r'''
import json as _json, random as _random, hashlib as _hashlib, signal as _signal, re as _re
import io as _io, contextlib as _ctx, time as _time, operator as _operator, sys as _sys
import mpmath as _mp
from sage.repl.preparse import preparse as _preparse
from sage.symbolic.expression import Expression as _Expr
from sage.structure.element import Vector as _Vector

_CLAIM = _json.loads(_CLAIM_JSON)
_CFG = _json.loads(_CFG_JSON)
_ALLOWED = _json.loads(_ALLOWED_JSON)
_O = _CLAIM.get('objects') or {}
_DOMAIN = _CLAIM.get('domain', 'real')
_SEED = str(_CLAIM.get('claim_hash', ''))

class _Timeout(BaseException):
    pass

class _FormatError(Exception):
    pass

class _ClaimError(Exception):
    pass

class _NA(Exception):
    pass

def _on_alarm(*_a):
    raise _Timeout()

class _timed(object):
    def __init__(self, seconds):
        self.s = float(seconds)
    def __enter__(self):
        self.on = hasattr(_signal, 'setitimer')
        if self.on:
            self.t0 = _time.monotonic()
            self.h = _signal.signal(_signal.SIGALRM, _on_alarm)
            self.prev = float(_signal.setitimer(_signal.ITIMER_REAL, float(self.s))[0])
            if self.prev > 0 and self.prev < self.s:
                _signal.setitimer(_signal.ITIMER_REAL, float(self.prev))
        return self
    def __exit__(self, *exc):
        if self.on:
            _signal.setitimer(_signal.ITIMER_REAL, float(0))
            _signal.signal(_signal.SIGALRM, self.h)
            if self.prev > 0:
                left = self.prev - (_time.monotonic() - self.t0)
                _signal.setitimer(_signal.ITIMER_REAL, float(max(left, 0.001)))
        return False

def _emit(tag, *fields):
    clean = [str(f).replace('\r', ' ').replace('\n', ' ') for f in fields]
    print(('__%s_%s__|' % (tag, _RUN_TOKEN)) + '|'.join(clean))

_ST = {'closed': set(), 'fail': False, 'checker': '', 'tier': 0, 'go': False}

def _ev(prop, verdict, certain=False, detail='', checker=None):
    certain = bool(certain) and verdict in ('pass', 'fail')
    _emit('CHECK', checker or _ST['checker'], _ST['tier'], prop, verdict, 'C' if certain else 'U', str(detail)[:600])
    if certain:
        _ST['closed'].add(prop)
        if verdict == 'fail':
            _ST['fail'] = True

def _run_check(checker, tier, prop, fn, timeout=None):
    if not _ST['go'] or _ST['fail'] or prop in _ST['closed']:
        return
    _ST['checker'] = checker
    _ST['tier'] = tier
    t = float(_CFG['check_timeout']) if timeout is None else float(timeout)
    try:
        if t > 0:
            with _timed(t):
                fn()
        else:
            fn()
    except (_Timeout, KeyboardInterrupt):
        _ev(prop, 'undecided', False, 'timed out after %g s' % t)
    except _NA as ex:
        _ev(prop, 'undecided', False, 'not applicable: %s' % (ex,))
    except Exception as ex:
        _ev(prop, 'undecided', False, 'checker crashed: %s: %s' % (type(ex).__name__, ex))

def _guard(seconds, fn, *args):
    try:
        with _timed(seconds):
            return True, fn(*args)
    except (_Timeout, KeyboardInterrupt):
        return False, 'timed out after %g s' % float(seconds)
    except Exception as ex:
        return False, '%s: %s' % (type(ex).__name__, str(ex)[:150])

import sage.all as _sa
_SYMS = {}
for _n in _ALLOWED:
    if hasattr(_sa, _n):
        _SYMS[_n] = getattr(_sa, _n)
_SYMS['abs'] = abs_symbolic
_SYMS['e'] = e
_SYMS['I'] = I
_SYMS['pi'] = pi
_SYMS['oo'] = oo
_SYMS['Infinity'] = Infinity
_SYMS['infinity'] = infinity

_V = {}
for _n in list(_CLAIM.get('vars') or []) + list(_O.get('unknowns') or []):
    _V[_n] = SR.var(_n)

_FORBID = _re.compile(r"__|[;`'\"\\@:{}$?#]|\blambda\b|\bimport\b")
_IDENT = _re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

def _parse(s, extra=None):
    s = str(s)
    if len(s) > 4000:
        raise _ClaimError('claim string too long')
    m = _FORBID.search(s)
    if m:
        raise _ClaimError('forbidden token %r in claim string %r' % (m.group(0), s))
    loc = dict(_SYMS)
    loc.update(_V)
    loc.update(extra or {})
    for name in _IDENT.findall(s):
        if name not in loc:
            raise _ClaimError('symbol %r is not allowed in claim string %r' % (name, s))
    return sage_eval(s, locals=loc)

def _rng(tag):
    h = _hashlib.sha256((_SEED + '|' + str(tag)).encode('utf-8')).hexdigest()
    return _random.Random(int(h[:16], 16))

_DENOMS = [7, 11, 13, 17, 100]

def _draw(rng, domain, lo=-4, hi=4):
    if domain == 'integer':
        return ZZ(rng.randint(-12, 12))
    num = QQ(rng.randint(int(lo * 100), int(hi * 100))) / 100 + QQ(rng.randint(1, 6)) / QQ(rng.choice(_DENOMS))
    if domain == 'complex':
        return num + I * (QQ(rng.randint(-300, 300)) / 100)
    return num

def _assumptions():
    out = []
    for a in _CLAIM.get('assumptions') or []:
        out.append(_parse(a))
    return out

def _holds(rel, pt):
    try:
        r = rel.subs(pt)
        if r.is_relational():
            return bool(r)
        return bool(r != 0)
    except Exception:
        return False

def _points(tag, syms, count, tries=600, domain=None):
    domain = domain or _DOMAIN
    rng = _rng(tag)
    out = []
    for _k in range(int(tries)):
        if len(out) >= count:
            break
        pt = {s: _draw(rng, domain) for s in syms}
        if all(_holds(a, pt) for a in _ASSUME):
            out.append(pt)
    return out

_CF = ComplexField(200)
_CB = ComplexBallField(256)
_CI = ComplexIntervalField(256)

def _cnum(v, field=None):
    z = (field or _CF)(SR(v))
    if z.real().is_NaN() or z.imag().is_NaN() or z.real().is_infinity() or z.imag().is_infinity():
        raise ValueError('not finite')
    return z

def _ball(v):
    try:
        b = _CB(SR(v))
    except Exception:
        b = _CB(_CI(SR(v)))
    if not (b.real().is_finite() and b.imag().is_finite()):
        raise ValueError('ball not finite')
    return b

def _ball_finite(b):
    return b.real().is_finite() and b.imag().is_finite()

def _qqbar(v):
    return QQbar(SR(v))

def _infk(v):
    try:
        v = SR(v)
    except Exception:
        return None
    if v.is_positive_infinity():
        return '+oo'
    if v.is_negative_infinity():
        return '-oo'
    if v.is_infinity():
        return 'oo'
    return None

def _undefined(v):
    try:
        s = str(SR(v))
    except Exception:
        return True
    return s in ('und', 'ind') or 'und' in [str(t) for t in SR(v).variables()]

def _has_unevaluated(v):
    s = str(v)
    return any(k in s for k in ('integrate(', 'limit(', 'sum(', 'diff(', 'D['))

def _short(v, digits=8):
    try:
        z = _cnum(v)
        if abs(z.imag()) < 1e-30:
            return str(z.real().n(digits=digits))
        return str(z.n(digits=digits))
    except Exception:
        return str(v)[:80]

def _ball_str(b):
    try:
        return '%s (+/- %.1e)' % (_short(b.mid()), float(b.rad()))
    except Exception:
        return str(b)[:80]

def _show(v):
    try:
        if v in QQbar and not v in QQ:
            return str(QQbar(v).radical_expression())
    except Exception:
        pass
    return str(v)

def _simp_zero(expr):
    expr = SR(expr)
    if expr.is_trivial_zero():
        return True, 'trivially 0'
    attempts = [('simplify_full', lambda t: t.simplify_full()),
                ('trig_expand+simplify_full', lambda t: t.expand_trig().simplify_full()),
                ('exponentialize+simplify_full', lambda t: t.exponentialize().simplify_full())]
    if _POSITIVE_VARS:
        attempts.append(('canonicalize_radical', lambda t: t.canonicalize_radical().simplify_full()))
    for label, f in attempts:
        ok, r = _guard(min(float(_CFG['check_timeout']), 10.0), f, expr)
        if ok and SR(r).is_trivial_zero():
            return True, label
    return False, 'could not simplify the residual to 0'

def _denoms(ex, acc):
    ex = SR(ex)
    if ex.operator() is _operator.pow:
        b, k = ex.operands()
        if k.is_numeric() and k < 0 and not any(bool((b - d).is_trivial_zero()) for d in acc):
            acc.append(b)
    for o in ex.operands():
        _denoms(o, acc)
    return acc

def _ratfield(syms):
    names = [str(s) for s in syms]
    return [PolynomialRing(K, names).fraction_field() for K in (QQ, QQbar)]

def _exact_zero(expr):
    expr = SR(expr)
    syms = expr.variables()
    if not syms:
        try:
            return _qqbar(expr) == 0
        except Exception:
            raise _NA('the value is not an algebraic number')
    for F in _ratfield(syms):
        try:
            return F(expr) == 0
        except Exception:
            continue
    raise _NA('not a rational function over QQbar')

def _ball_vs(a, ref_ball):
    b = _ball(a)
    d = b - ref_ball
    return (not d.contains_zero()), b

from sage.structure.element import Matrix as _MatrixEl

def _inexact(obj):
    if obj is None or isinstance(obj, (bool, str)):
        return False
    if isinstance(obj, float) or isinstance(obj, complex):
        return True
    if isinstance(obj, (list, tuple)):
        return any(_inexact(t) for t in obj)
    if isinstance(obj, dict):
        return any(_inexact(t) for t in obj.values())
    try:
        P = obj.parent()
    except Exception:
        return False
    if isinstance(obj, (_MatrixEl, _Vector)):
        R = P.base_ring()
        if R is SR:
            return any(_inexact(t) for t in obj.list())
        try:
            return not R.is_exact()
        except Exception:
            return False
    if P is SR:
        if obj.is_numeric():
            try:
                return not obj.pyobject().parent().is_exact()
            except Exception:
                return False
        return any(_inexact(o) for o in obj.operands())
    try:
        return not P.is_exact()
    except Exception:
        return False

def _claim_value(v):
    if isinstance(v, str):
        return SR(_parse(v))
    return SR(ZZ(v))

def _best_matrix(rows):
    for R in (QQ, QQbar):
        try:
            return matrix(R, rows)
        except Exception:
            pass
    return matrix(SR, rows)

def _claim_matrix(value, what='objects.matrix'):
    if not isinstance(value, (list, tuple)) or not value or not all(isinstance(r, (list, tuple)) for r in value):
        raise _ClaimError('%s must be a list of rows' % what)
    return _best_matrix([[_claim_value(v) for v in r] for r in value])

def _claim_vector(value, what='objects.rhs'):
    if not isinstance(value, (list, tuple)) or not value or any(isinstance(v, (list, tuple)) for v in value):
        raise _ClaimError('%s must be a flat list of entries' % what)
    return _best_matrix([[_claim_value(v)] for v in value]).column(0)

def _named_value(x, name=None):
    """y == expr names its value when y is a symbol the claim does not use (or is the unknown function's name)."""
    if isinstance(x, _Expr) and x.is_relational() and x.operator() is _operator.eq:
        lhs, rhs = x.lhs(), x.rhs()
        if lhs.is_symbol() and lhs not in rhs.variables() and (str(lhs) == name or lhs not in set(_V.values())):
            return rhs
    return x

def _answer_matrix(x, what, shape=None):
    if isinstance(x, _MatrixEl):
        M = x
    elif isinstance(x, (list, tuple)) and x and all(isinstance(r, (list, tuple, _Vector)) for r in x):
        rows = [list(r) for r in x]
        if any(len(r) != len(rows[0]) for r in rows):
            raise _FormatError('%s has rows of different lengths' % what)
        try:
            M = matrix(rows)
        except Exception as ex:
            raise _FormatError('%s is not a matrix: %s' % (what, ex))
    else:
        raise _FormatError('%s must be a matrix, got %s' % (what, type(x).__name__))
    if shape is not None and (M.nrows(), M.ncols()) != tuple(shape):
        raise _FormatError('%s must be %dx%d, got %dx%d' % (what, shape[0], shape[1], M.nrows(), M.ncols()))
    if _inexact(M):
        try:
            return M.change_ring(CDF)
        except Exception as ex:
            raise _FormatError('%s has entries that are not numbers: %s' % (what, ex))
    try:
        return _best_matrix([list(r) for r in M.rows()]) if M.nrows() else M
    except Exception as ex:
        raise _FormatError('%s could not be read: %s' % (what, ex))

def _answer_vector(x, what, n=None):
    if isinstance(x, _MatrixEl):
        if x.ncols() == 1:
            x = x.column(0)
        elif x.nrows() == 1:
            x = x.row(0)
        else:
            raise _FormatError('%s must be a vector, got a %dx%d matrix' % (what, x.nrows(), x.ncols()))
    if isinstance(x, _Vector):
        items = list(x)
    elif isinstance(x, (list, tuple)) and not any(isinstance(t, (list, tuple, _Vector, _MatrixEl)) for t in x):
        items = list(x)
    else:
        raise _FormatError('%s must be a vector, got %s' % (what, type(x).__name__))
    if not items:
        raise _FormatError('%s is empty' % what)
    if n is not None and len(items) != n:
        raise _FormatError('%s must have %d entries, got %d' % (what, n, len(items)))
    for t in items:
        if isinstance(t, (str, bool)) or (isinstance(t, _Expr) and t.is_relational()):
            raise _FormatError('%s has an entry %r that is not a number or expression' % (what, t))
    M = _answer_matrix([[t] for t in items], what)
    return M.column(0)

def _parse_point(item, X):
    n = len(X)
    if isinstance(item, dict):
        d = {}
        for k, w in item.items():
            d[SR.var(k) if isinstance(k, str) else SR(k)] = w
        if set(d) != set(X):
            raise _FormatError('point %s must assign exactly the variables %s' % (item, ', '.join(map(str, X))))
        vals = [SR(d[u]) for u in X]
    elif isinstance(item, (list, tuple, _Vector)):
        items = list(item)
        if items and all(isinstance(t, _Expr) and t.is_relational() for t in items):
            d = {}
            for t in items:
                if t.operator() is not _operator.eq or t.lhs() not in X:
                    raise _FormatError('point %s must be written as values or var == value' % (item,))
                d[t.lhs()] = t.rhs()
            if set(d) != set(X):
                raise _FormatError('point %s does not assign every variable' % (item,))
            vals = [SR(d[u]) for u in X]
        elif len(items) == n:
            vals = [SR(t) for t in items]
        else:
            raise _FormatError('point %s has %d entries but there are %d variables' % (item, len(items), n))
    elif isinstance(item, _Expr) and item.is_relational():
        if n != 1 or item.operator() is not _operator.eq or item.lhs() != X[0]:
            raise _FormatError('point %s must be a value' % item)
        vals = [SR(item.rhs())]
    else:
        if n != 1:
            raise _FormatError('with %d variables each point must be a tuple, list or dict, got %s' % (n, item))
        vals = [SR(item)]
    for w in vals:
        if isinstance(w, _Expr) and w.is_relational():
            raise _FormatError('point entry %s is a relation, expected a value' % w)
        if w.variables():
            raise _FormatError('point entry %s is not a number: it contains %s' % (w, ', '.join(map(str, w.variables()))))
        if _infk(w) or _undefined(w):
            raise _FormatError('point entry %s is not a finite number' % w)
    return tuple(vals)

_BACKENDS = [str(b) for b in _CFG.get('backends', [])]
_ASSUME = []
_POSITIVE_VARS = False
'''

SAGE_SETUP = r'''
def _setup_assumptions():
    global _ASSUME, _POSITIVE_VARS
    _ASSUME = _assumptions()
    for _a in _ASSUME:
        try:
            assume(_a)
        except Exception as ex:
            raise _ClaimError('assumption %s rejected by Sage: %s' % (_a, ex))
    if _DOMAIN in ('real', 'rational', 'integer'):
        for _s in _V.values():
            try:
                assume(_s, 'integer' if _DOMAIN == 'integer' else 'real')
            except Exception:
                pass
    pos = set()
    for _a in _ASSUME:
        try:
            if _a.operator() in (_operator.gt, _operator.ge) and _a.lhs() in _V.values() and _a.rhs().is_numeric() and _a.rhs() >= 0:
                pos.add(_a.lhs())
        except Exception:
            pass
    _POSITIVE_VARS = bool(_V) and all(s in pos for s in _V.values())
'''
