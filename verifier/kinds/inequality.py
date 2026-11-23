from __future__ import annotations

from ._univariate import SAGE_UNIVARIATE

REQUIRED = ("truth",)
FORMAT_FN = "_in_prepare"

ANSWER_FORMAT = ("True if the statement holds at every point of the region, False if it does not (a Python bool; "
                 "use bool(...) on a relation). Optional CERTIFICATE: for True, a sum-of-squares list "
                 "[(w, g), ...] with rational w >= 0 and lhs - rhs == sum(w*g^2); for False, a counterexample "
                 "point (a number for one variable, a tuple in the order of vars, or a dict)")

PROPERTY_TEXT = {"truth": "FINAL_ANSWER states correctly whether the statement holds at every point of the region"}


def tier_entries(claim: dict, tier: int) -> list[tuple[str, str, float | None]]:
    table = {
        0: [("truth", "_in_t0", None)],
        1: [("truth", "_in_t1", None)],
        3: [("truth", "_in_t3", None)],
        4: [("truth", "_in_t4", None)],
    }
    return table.get(tier, [])


SAGE = SAGE_UNIVARIATE + r'''
_IN = {}
_IN_OPS = (_operator.gt, _operator.ge, _operator.lt, _operator.le)
_IN_REGION_OPS = (_operator.gt, _operator.ge, _operator.lt, _operator.le, _operator.ne, _operator.eq)
_IN_MAX_BOXES = 4000

def _in_prepare():
    if _DOMAIN != 'real':
        raise _ClaimError('inequality claims must use the real domain, got %r' % _DOMAIN)
    names = list(_CLAIM.get('vars') or [])
    if not names:
        raise _ClaimError('vars must list the variables of the statement')
    X = [_V[n] for n in names]
    src = _O.get('statement')
    if not src:
        raise _ClaimError('objects.statement is missing')
    r = _parse(src)
    if isinstance(r, bool) or not (isinstance(r, _Expr) and r.is_relational()) or r.operator() not in _IN_OPS:
        raise _ClaimError('the statement %r must be an inequality using <, <=, > or >=' % src)
    op = r.operator()
    if op in (_operator.gt, _operator.ge):
        h = SR(r.lhs() - r.rhs())
    else:
        h = SR(r.rhs() - r.lhs())
    strict = op in (_operator.gt, _operator.lt)
    if set(h.variables()) - set(X):
        raise _ClaimError('the statement contains symbols that are not in vars')
    region = []
    for s in list(_O.get('region') or []):
        q = _parse(s)
        if isinstance(q, bool) or not (isinstance(q, _Expr) and q.is_relational()) or q.operator() not in _IN_REGION_OPS:
            raise _ClaimError('region constraint %r must be a relation' % s)
        g = SR(q.lhs() - q.rhs())
        if set(g.variables()) - set(X):
            raise _ClaimError('region constraint %r contains symbols that are not in vars' % s)
        region.append((q.operator(), g, s))
    raw = FINAL_ANSWER
    if not isinstance(raw, bool):
        if isinstance(raw, _Expr) and raw.is_relational():
            raise _FormatError('FINAL_ANSWER must be True or False, got the relation %s; use bool(...) or state the result' % raw)
        raise _FormatError('FINAL_ANSWER must be True or False, got %s' % type(raw).__name__)
    stmt = [(_operator.gt if strict else _operator.ge, h, src)]
    _IN.update(X=X, h=h, strict=strict, region=region, stmt=stmt, claim=raw, src=src, cert=CERTIFICATE)

def _in_fmt(pt):
    X = _IN['X']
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

def _in_verdict(truth, certain, how, where=None):
    if truth == _IN['claim']:
        if truth:
            _ev('truth', 'pass', certain, 'the statement holds at every point of the region (%s)' % how)
        else:
            _ev('truth', 'pass', certain, 'the statement fails at %s, which is in the region (%s)' % (where, how) if where else 'the statement fails somewhere in the region (%s)' % how)
    else:
        if truth:
            _ev('truth', 'fail', certain, 'FINAL_ANSWER is False, but the statement holds at every point of the region (%s)' % how)
        else:
            _ev('truth', 'fail', certain, 'FINAL_ANSWER is True, but the statement fails at %s, which is in the region (%s)' % (where, how) if where else 'FINAL_ANSWER is True, but the statement fails somewhere in the region (%s)' % how)

def _in_counterexample_exact(pt):
    sub = dict(zip(_IN['X'], [SR(w) for w in pt]))
    def val(g):
        try:
            return AA(SR(g).subs(sub))
        except (ZeroDivisionError, ValueError) as ex:
            if isinstance(ex, ZeroDivisionError) or 'division by zero' in str(ex):
                return None
            raise _NA('the value at %s is not an algebraic number' % _in_fmt(pt))
        except Exception:
            raise _NA('the value at %s is not an algebraic number' % _in_fmt(pt))
    for op, g, s in _IN['region']:
        v = val(g)
        if v is None or not _uv_holds(op, v.sign()):
            return False
    v = val(_IN['h'])
    if v is None:
        return True
    return not _uv_holds(_IN['stmt'][0][0], v.sign())

def _in_t0():
    cert = _IN['cert']
    if _IN['claim'] is False and cert is not None:
        try:
            pt = _parse_point(cert, _IN['X'])
        except _FormatError:
            pt = None
        if pt is not None:
            try:
                bad = _in_counterexample_exact(pt)
            except _NA:
                bad = None
            if bad:
                _in_verdict(False, True, 'the CERTIFICATE counterexample checked exactly', _in_fmt(pt))
                return
    X = _IN['X']
    if len(X) != 1:
        raise _NA('exact analysis is implemented for one variable')
    x = X[0]
    rels = _IN['region']
    crit = _uv_critical([_IN['h']] + [g for op, g, s in rels], x)
    for p, is_crit in _uv_test_points(crit):
        inside, _w = _uv_truth_exact(rels, x, p)
        if not inside:
            continue
        ok, why = _uv_truth_exact(_IN['stmt'], x, p)
        if not ok:
            _in_verdict(False, True, 'exact sign analysis at %d critical points and the gaps between them' % len(crit), _in_fmt((p,)) + why)
            return
    _in_verdict(True, True, 'exact sign analysis at %d critical points and the gaps between them' % len(crit))

def _in_t1():
    cert = _IN['cert']
    if _IN['claim'] is not True or cert is None:
        raise _NA('no sum-of-squares CERTIFICATE given')
    X = _IN['X']
    R = PolynomialRing(QQ, [str(v) for v in X])
    try:
        H = R(SR(_IN['h']).expand())
    except Exception:
        raise _NA('the statement is not a polynomial inequality over QQ')
    if not isinstance(cert, (list, tuple)) or not cert:
        raise _NA('CERTIFICATE must be a non-empty list of (w, g) pairs')
    total = R(0)
    const = False
    for item in cert:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise _NA('CERTIFICATE entry %s is not a (w, g) pair' % (item,))
        try:
            w = QQ(item[0])
            g = R(SR(item[1]).expand())
        except Exception:
            raise _NA('CERTIFICATE entry %s does not have a rational weight and a polynomial' % (item,))
        if w < 0:
            raise _NA('CERTIFICATE weight %s is negative' % w)
        if w > 0 and g != 0 and g.is_constant():
            const = True
        total += w * g ** 2
    if total != H:
        raise _NA('the CERTIFICATE does not expand back to lhs - rhs')
    if _IN['strict'] and not const:
        raise _NA('a strict inequality needs a positive constant term in the CERTIFICATE')
    _in_verdict(True, True, 'the sum-of-squares CERTIFICATE expands back exactly')

def _in_bounds():
    lo = {v: None for v in _IN['X']}
    hi = {v: None for v in _IN['X']}
    for op, g, s in _IN['region']:
        if op not in (_operator.gt, _operator.ge, _operator.lt, _operator.le):
            continue
        vs = g.variables()
        if len(vs) != 1 or vs[0] not in lo:
            continue
        v = vs[0]
        try:
            if g.degree(v) != 1:
                continue
            c = SR(g.coefficient(v, 1))
            k = SR((g - c * v).expand())
            if c.variables() or k.variables():
                continue
            c = QQ(c)
            if c == 0:
                continue
            b = QQ(-k / c)
        except Exception:
            continue
        upper = (op in (_operator.lt, _operator.le)) == (c > 0)
        if upper:
            hi[v] = b if hi[v] is None else min(hi[v], b)
        else:
            lo[v] = b if lo[v] is None else max(lo[v], b)
    if any(lo[v] is None or hi[v] is None for v in _IN['X']):
        return None
    return [(lo[v], hi[v]) for v in _IN['X']]

def _in_box_sign(fc, box):
    try:
        iv = RIF(fc(*[RIF(a, b) for a, b in box]))
        if iv.is_NaN() or iv.lower().is_infinity() or iv.upper().is_infinity():
            return None
    except Exception:
        return None
    return iv

def _in_t3_boxes(box0):
    X = _IN['X']
    try:
        fh = fast_callable(SR(_IN['h']), vars=X, domain=RIF)
        fr = [(op, fast_callable(SR(g), vars=X, domain=RIF)) for op, g, s in _IN['region']]
    except Exception:
        return None
    stack = [box0]
    done = 0
    while stack:
        box = stack.pop()
        done += 1
        if done > _IN_MAX_BOXES:
            return None
        outside = False
        inside = True
        for op, f in fr:
            iv = _in_box_sign(f, box)
            if iv is None:
                inside = False
                continue
            if op in (_operator.gt, _operator.ge):
                if iv.upper() < 0 or (op is _operator.gt and iv.upper() <= 0):
                    outside = True
                if not (iv.lower() > 0 or (op is _operator.ge and iv.lower() >= 0)):
                    inside = False
            elif op in (_operator.lt, _operator.le):
                if iv.lower() > 0 or (op is _operator.lt and iv.lower() >= 0):
                    outside = True
                if not (iv.upper() < 0 or (op is _operator.le and iv.upper() <= 0)):
                    inside = False
            else:
                inside = False
        if outside:
            continue
        iv = _in_box_sign(fh, box)
        if iv is not None:
            if iv.lower() > 0 or (not _IN['strict'] and iv.lower() >= 0):
                continue
            if inside and (iv.upper() < 0 or (_IN['strict'] and iv.upper() <= 0)):
                return ('fail', box)
        widths = [b - a for a, b in box]
        k = max(range(len(box)), key=lambda i: widths[i])
        if widths[k] < QQ(1) / 10**6:
            return None
        a, b = box[k]
        m = (a + b) / 2
        left = list(box)
        right = list(box)
        left[k] = (a, m)
        right[k] = (m, b)
        stack += [left, right]
    return ('pass', done)

def _in_probe(tag, count):
    X = _IN['X']
    pts = [tuple(p[v] for v in X) for p in _points(tag, X, count, domain='real')]
    box = _in_bounds()
    if box:
        rng = _rng(tag + '-box')
        for _k in range(count):
            pts.append(tuple(a + (b - a) * QQ(rng.randint(0, 1000)) / 1000 for a, b in box))
    if len(X) == 1:
        pts += [(QQ(k),) for k in (-1000, -100, -10, -1, 0, 1, 10, 100, 1000)]
    return pts

def _in_t3():
    box = _in_bounds()
    if box is not None:
        res = _in_t3_boxes(box)
        if res is not None and res[0] == 'pass':
            _in_verdict(True, True, 'interval arithmetic on %d sub-boxes of the bounded region' % res[1])
            return
        if res is not None and res[0] == 'fail':
            b = res[1]
            mid = tuple((a + c) / 2 for a, c in b)
            _in_verdict(False, True, 'interval arithmetic on a sub-box of the region', 'every point of a small box around ' + _in_fmt(mid))
            return
    for pt in _in_probe('in-t3', int(_CFG.get('interval_points', 8)) * 3):
        sub = dict(zip(_IN['X'], [SR(w) for w in pt]))
        inside, _w = _uv_truth_ball(_IN['region'], sub)
        if inside is not True:
            continue
        ok, why = _uv_truth_ball(_IN['stmt'], sub)
        if ok is False:
            _in_verdict(False, True, 'ball arithmetic', _in_fmt(pt) + why)
            return
    raise _NA('no proof on a bounded region and no counterexample at the seeded points')

def _in_local_minima():
    X = _IN['X']
    n = len(X)
    try:
        fcs = [fast_callable(SR(_IN['h']).diff(v), vars=X, domain=RDF) for v in X]
    except Exception:
        return []
    def g(*z):
        vals = [float(f(*[float(t) for t in z])) for f in fcs]
        return vals[0] if n == 1 else vals
    rng = _rng('in-t4-local')
    out = []
    for _k in range(max(10, int(_CFG.get('root_starts', 60)) // 2)):
        z0 = [_mp.mpf(rng.uniform(-10, 10)) for _v in X]
        try:
            r = _mp.findroot(g, z0[0] if n == 1 else tuple(z0))
        except Exception:
            continue
        r = [float(r)] if n == 1 else [float(t) for t in (r if isinstance(r, (list, tuple)) else list(r))]
        if any(not (t == t) or abs(t) > 1e6 for t in r):
            continue
        out.append(tuple(QQ(RealField(200)(t)) for t in r))
    return out

def _in_t4():
    pts = _in_probe('in-t4', int(_CFG.get('numeric_points', 20)) * 5) + _in_local_minima()
    for pt in pts:
        sub = dict(zip(_IN['X'], [SR(w) for w in pt]))
        inside, _w = _uv_truth_num(_IN['region'], sub)
        if inside is not True:
            continue
        ok, why = _uv_truth_num(_IN['stmt'], sub)
        if ok is not False:
            continue
        r_in, _w = _uv_truth_ball(_IN['region'], sub)
        r_ok, why2 = _uv_truth_ball(_IN['stmt'], sub)
        if r_in is True and r_ok is False:
            _in_verdict(False, True, 'a seeded search found the point and ball arithmetic confirmed it', _in_fmt(pt) + why2)
            return
    raise _NA('the seeded search found no confirmed counterexample (%d points); sampling cannot prove the statement' % len(pts))
'''
