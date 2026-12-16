"""Form-tolerant regrade of blanks the strict grader did not mark correct (post hoc, see docs/GRADER_TOLERANT.md).

The strict grader (evaluation/grade_answers.py) is frozen and stays the primary analysis. This module reads a
condition's result.json files and its strict grades.jsonl and writes grades_tolerant.jsonl next to it.
"""
from fractions import Fraction
from itertools import permutations
import json
import os
import re
import secrets
import time

from evaluation import grade_answers as strict
from evaluation.retry import wait_seconds

CORRECTIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "key_corrections_test150.json")
CONST = re.compile(r"^(C|c|K)_?[0-9]*$")
KNOWN = {"sin", "cos", "tan", "sec", "csc", "cot", "arcsin", "arccos", "arctan", "asin", "acos", "atan",
         "sinh", "cosh", "tanh", "log", "ln", "exp", "sqrt", "abs", "e", "pi", "I", "oo", "inf", "floor", "ceil",
         "piecewise", "on", "True", "False", "true", "false"}
EMPTY = {"()", "{}", "\\emptyset", "emptyset", "\\varnothing", "none", "nosolution", "dne", "theemptyset"}
LEADING_LETTER = re.compile(r"^\(?([A-Z])[.):]\s")


# ---------- T1 notation ----------

def _latex(s):
    s = re.sub(r"\\text\s*\{([^{}]*)\}", r"\1", str(s))
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"((\1)/(\2))", s)
    s = s.replace("\\cdot", "*").replace("\\left", "").replace("\\right", "")
    s = re.sub(r"\ba(cos|sin|tan)\(", r"arc\1(", s)
    return s


def norm_keep(s):
    """strict.norm_math without dropping a leading 'y =': equations keep both sides."""
    s = _latex(s).strip().replace("**", "^")
    s = s.replace("[", "(").replace("]", ")").replace("{", "(").replace("}", ")")
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(?<=[(,])[A-Za-z_]\w*:", "", s)
    s = re.sub(r"\|([^|]*)\|", r"abs(\1)", s)
    s = re.sub(r"\bln\(", "log(", s)
    return re.sub(r"\*?d(?:t|x|y|z|s|r|u|v|theta)$", "", s)


def norm(s):
    s = norm_keep(s)
    return re.sub(r"^[A-Za-z_]\w*(\([A-Za-z_]\w*\))?={1,2}(?!=)", "", s)


# ---------- T2 equations ----------

def equation(s):
    """'L == R' or 'L = R' as '(L)-(R)', else None."""
    depth, hits, i = 0, [], 0
    while i < len(s):
        ch = s[i]
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "=" and depth == 0 and (i == 0 or s[i - 1] not in "<>!"):
            width = 2 if s[i + 1:i + 2] == "=" else 1
            hits.append((i, width))
            i += width
            continue
        i += 1
    if len(hits) != 1:
        return None
    pos, width = hits[0]
    lhs, rhs = s[:pos], s[pos + width:]
    return f"({lhs})-({rhs})" if lhs and rhs and rhs[0] not in "<>=" else None


# ---------- T3 piecewise ----------

def _bound(x):
    x = x.strip()
    if x in ("+oo", "oo", "+infinity", "infinity"):
        return float("inf")
    if x in ("-oo", "-infinity"):
        return float("-inf")
    return float(Fraction(x))


def _holds_at_one(cond):
    c = cond.replace("\\geqslant", ">=").replace("\\leqslant", "<=").replace("\\geq", ">=").replace("\\leq", "<=")
    c = c.replace("\\ge", ">=").replace("\\le", "<=").replace("\\lt", "<").replace("\\gt", ">")
    c = re.sub(r"[\s.,]+$", "", re.sub(r"\s+", "", c))
    ops = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
    m = re.fullmatch(r"([A-Za-z])(<=|>=|<|>)(-?[\d./]+)", c)
    if m:
        return ops[m.group(2)](1.0, _bound(m.group(3)))
    m = re.fullmatch(r"(-?[\d./]+)(<=|>=|<|>)([A-Za-z])", c)
    if m:
        return ops[m.group(2)](_bound(m.group(1)), 1.0)
    return None


def piecewise_branch(raw):
    """The branch of a piecewise answer that holds at 1, else None."""
    s = str(raw)
    m = re.fullmatch(r"\s*piecewise\((.*);\s*\w+\)\s*", s, re.S)
    if m:
        for expr, lo, hi in re.findall(r"\w+\|-->(.+?) on [(\[]([^,]+),\s*([^)\]]+)[)\]]", m.group(1)):
            try:
                if _bound(lo) < 1 < _bound(hi):
                    return expr.strip()
            except (ValueError, ZeroDivisionError):
                return None
        return None
    m = re.search(r"\\begin\{cases\}(.*)\\end\{cases\}", s, re.S)
    if m:
        for row in re.split(r"\\\\", m.group(1)):
            if "&" not in row:
                continue
            expr, cond = row.split("&", 1)
            if _holds_at_one(cond):
                expr = norm(expr.strip().rstrip(","))
                return re.sub(r"(\d)([A-Za-z(])", r"\1*\2", expr)
        return None
    parts = strict.split_top(norm(s))
    if len(parts) >= 4 and len(parts) % 2 == 0 and all(re.search(r"[<>]", p) for p in parts[1::2]):
        for expr, cond in zip(parts[0::2], parts[1::2]):
            if _holds_at_one(cond):
                return expr
    return None


# ---------- T6 constants and log|u| ----------

def declared_constants(question):
    return set(re.findall(r"use\s+\$?([A-Za-z])\$?\s+as\s+(?:your|the|an?)\s+(?:arbitrary\s+)?constant",
                          question or "", re.I))


def identifiers(s):
    return [t for t in re.findall(r"[A-Za-z_][A-Za-z_0-9]*", s) if t not in KNOWN]


def zero_constants(g, e, declared):
    got = set(identifiers(g))
    additive = lambda t: re.search(rf"(^|[+\-]){t}($|[+\-])", e)
    return sorted({t for t in identifiers(e) if (CONST.match(t) or t in declared) and t not in got and additive(t)})


def log_abs(s):
    """log(X) -> log(abs(X)) for every log not already of an abs."""
    out, i = "", 0
    while True:
        j = s.find("log(", i)
        if j < 0:
            return out + s[i:]
        k, depth = j + 4, 1
        while k < len(s) and depth:
            depth += {"(": 1, ")": -1}.get(s[k], 0)
            k += 1
        inner = s[j + 4:k - 1]
        inner = log_abs(inner)
        wrapped = inner if inner.startswith("abs(") and strict._balanced(inner[4:-1]) else f"abs({inner})"
        out += s[i:j] + f"log({wrapped})"
        i = k


# ---------- T7 rounding ----------

def rounding_tol(question):
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
    m = re.search(r"\b(\d|one|two|three|four|five|six)\s+decimal\s+places", question or "", re.I)
    if not m:
        return None
    n = int(m.group(1)) if m.group(1).isdigit() else words[m.group(1).lower()]
    return 0.5 * 10 ** -n + 1e-12


# ---------- T4 choice letters ----------

def choice_text(got, exp):
    g = _latex(got).strip()
    if strict.letter_set(exp) is not None:
        m = LEADING_LETTER.match(g + " ")
        if m and len(strict.letter_set(exp)) == 1:
            return m.group(1)
        joined = re.sub(r"\s*(?:\band\b|&)\s*", ",", g)
        if strict.letter_set(joined) is not None:
            return joined
    return g


# ---------- T5 order ----------

def permutable_groups(question, n_blanks):
    q = question or ""
    groups = []
    for m in re.finditer(r"\[ANS\]\s*\+\s*\[ANS\]", q):
        first = q[:m.start()].count("[ANS]")
        groups.append([first, first + 1])
    if re.search(r"\bbasis\b", q, re.I) and not strict.basis_blocks(q) and n_blanks >= 2:
        groups.append(list(range(n_blanks)))
    return [g for g in groups if max(g) < n_blanks]


# ---------- T9 renaming ----------

def renaming(got, expected):
    got_ids = [t for s in got for t in identifiers(norm(s))]
    exp_ids = [t for s in expected for t in identifiers(norm(s))]
    g_only = list(dict.fromkeys(t for t in got_ids if t not in set(exp_ids)))
    e_only = list(dict.fromkeys(t for t in exp_ids if t not in set(got_ids)))
    if not g_only or len(g_only) != len(e_only) or len(g_only) > 6:
        return None
    return dict(zip(g_only, e_only))


def rename(s, mapping):
    return re.sub(r"[A-Za-z_][A-Za-z_0-9]*", lambda m: mapping.get(m.group(), m.group()), s)


# ---------- candidates ----------

def math_candidates(got, exp, question, correction):
    """(answer parts, key parts, opts, rule) comparisons for one math blank."""
    declared = declared_constants(question)
    unordered = bool(re.search(r"comma[- ]separated\s+list", question or "", re.I))
    tol = rounding_tol(question)
    keys = [(exp, "")]
    for k in (correction or {}).get("keys", []):
        keys.append((k, "key correction"))
    answers = [(got, "")]
    branch = piecewise_branch(got)
    if branch:
        answers.append((branch, "T3"))
    out = []
    for a, a_rule in answers:
        for k, k_rule in keys:
            rules = [r for r in (a_rule, k_rule) if r]
            ga, ek = norm(a), norm(k)
            if norm_keep(k).lower() in EMPTY or ga.lower() in EMPTY:
                continue
            opts = {"unordered": unordered, "consts": sorted(declared)}
            if tol:
                opts["abs"] = tol
            zero = zero_constants(ga, ek, declared)
            if zero:
                opts["zero"] = zero
            if re.search(r"log\(abs\(", ek):
                ga, ek = log_abs(ga), log_abs(ek)
            out.append((strict.split_top(ga), strict.split_top(ek), opts, "+".join(rules + ["T1"])))
            ge, ke = equation(norm_keep(a)), equation(norm_keep(k))
            if ge or ke:
                lhs, rhs = ge or norm(a), ke or norm(k)
                out.append(([lhs], [rhs], {"ratio": True}, "+".join(rules + ["T2"])))
    family = (correction or {}).get("family")
    if family:
        out.append((strict.split_top(norm(got)), [norm(family)],
                    {"fit": correction["fit"], "nonzero": correction.get("nonzero", [])}, "key correction"))
    return out


def text_correct(got, exp, atype, options, correction):
    keys = [exp] + (correction or {}).get("keys", [])
    g = choice_text(got, exp)
    for k in keys:
        if strict.text_verdict(g, k, atype, options) == "correct":
            return "T4" if k == exp else "key correction"
    return None


def empty_correct(got, exp):
    g = re.sub(r"\s+", "", _latex(got)).lower()
    e = re.sub(r"\s+", "", str(exp)).lower()
    return g in EMPTY and e in EMPTY


def proportional_triples(got, spec):
    try:
        triples = [tuple(Fraction(re.sub(r"\s+", "", got[i - 1])) for i in blk) for blk in spec["blanks"]]
    except (ValueError, ZeroDivisionError, IndexError):
        return False
    d = [Fraction(x) for x in spec["direction"]]
    ok = []
    for t in triples:
        r = t[0] / d[0] if d[0] else None
        ok.append(r is not None and r != 0 and all(x == r * y for x, y in zip(t, d)))
    return all(ok) and len(set(triples)) == len(triples)


# ---------- Sage ----------

SAGE = r'''
import json, signal, random, re
_MARK = %(mark)r
_ITEMS = json.loads(%(items)r)
_REL, _ABS = %(rel)r, %(abs)r
class _Slow(Exception):
    pass
def _alarm(*a):
    raise _Slow()
signal.signal(signal.SIGALRM, _alarm)
def _num(z):
    return CDF(z)
def _vs(*xs):
    out = set()
    for x in xs:
        out |= set(x.variables())
    return sorted(out, key=str)
def _sample(v, rng, consts):
    if str(v) in ("n", "k", "m", "j") and str(v) not in consts:
        return Integer(rng.randint(1, 9))
    return RDF(rng.uniform(0.3, 1.7))
def _numeric_close(a, b, seed, tol, consts):
    vs = _vs(a, b)
    rng = random.Random(int(seed))
    for _ in range(5 if vs else 1):
        sub = dict((v, _sample(v, rng, consts)) for v in vs)
        x, y = _num(a.subs(sub)), _num(b.subs(sub))
        if abs(x - y) > max(_REL * abs(y), tol):
            return False
    return True
def _ratio(a, b):
    vs = _vs(a, b)
    if not vs:
        return False
    rng = random.Random(int(11))
    rs = []
    for _ in range(6):
        sub = dict((v, _sample(v, rng, [])) for v in vs)
        x, y = _num(a.subs(sub)), _num(b.subs(sub))
        if abs(y) < 1e-12:
            if abs(x) > 1e-9:
                return False
            continue
        rs.append(x / y)
    return len(rs) >= 3 and abs(rs[0]) > 1e-9 and all(abs(r - rs[0]) <= 1e-6 * abs(rs[0]) for r in rs)
def _lsq(a, b, cb, shared, rng):
    from scipy.optimize import least_squares
    pts = [dict((v, _sample(v, rng, [])) for v in shared) for _ in range(len(cb) + 4)]
    fa = [complex(_num(a.subs(p))) for p in pts]
    def resid(c):
        bc = b.subs(dict(zip(cb, [RDF(t) for t in c])))
        out = []
        for p, x in zip(pts, fa):
            d = x - complex(_num(bc.subs(p)))
            out += [d.real, d.imag]
        return out
    for _ in range(6):
        try:
            fit = least_squares(resid, [float(rng.uniform(-3, 3)) for _ in cb])
        except Exception:
            continue
        if max(abs(t) for t in fit.fun) < 1e-7:
            return list(fit.x)
    return None
def _fit(a, b, names, nonzero):
    cb = [v for v in b.variables() if str(v) in names]
    if not cb or any(str(v) in names for v in a.variables()):
        return False
    shared = [v for v in _vs(a, b) if str(v) not in names]
    if not shared:
        return False
    x = _lsq(a, b, cb, shared, random.Random(int(7)))
    if x is None:
        return False
    if any(abs(t) < 1e-6 for v, t in zip(cb, x) if str(v) in nonzero):
        return False
    return _numeric_close(a, b.subs(dict(zip(cb, [RDF(t) for t in x]))), 99, _ABS, [])
def _const_like(v, consts):
    return re.match(r'^(C|c|K)_?[0-9]*$', str(v)) is not None or str(v) in consts
def _same_family(a, b, consts):
    va, vb = set(a.variables()), set(b.variables())
    ca = sorted([v for v in va if _const_like(v, consts) or v not in vb], key=str)
    cb = sorted([v for v in vb if _const_like(v, consts) or v not in va], key=str)
    shared = sorted((va | vb) - set(ca) - set(cb), key=str)
    if not ca or len(ca) != len(cb) or not shared:
        return False
    rng = random.Random(int(7))
    fixed = dict((v, RDF(rng.uniform(0.3, 1.7))) for v in ca)
    A = a.subs(fixed)
    x = _lsq(A, b, cb, shared, rng)
    if x is None:
        return False
    return _numeric_close(A, b.subs(dict(zip(cb, [RDF(t) for t in x]))), 99, _ABS, [])
def _close(a, b, o):
    if o.get("ratio"):
        try:
            return _ratio(a, b)
        except (TypeError, ValueError, ArithmeticError):
            return False
    consts = o.get("consts", [])
    try:
        if bool((a - b).simplify_full() == 0):
            return True
    except Exception:
        pass
    try:
        if _numeric_close(a, b, 2026, o.get("abs") or _ABS, consts):
            return True
    except (TypeError, ValueError, ArithmeticError):
        pass
    if o.get("fit"):
        return _fit(a, b, o["fit"], o.get("nonzero", []))
    return _same_family(a, b, consts)
def _eq(G, E, o):
    if len(G) != len(E):
        return False
    if not o.get("unordered"):
        return all(_close(a, b, o) for a, b in zip(G, E))
    left = list(G)
    for b in E:
        hit = next((a for a in left if _close(a, b, o)), None)
        if hit is None:
            return False
        left.remove(hit)
    return True
for key, gs, es, o in _ITEMS:
    try:
        signal.setitimer(signal.ITIMER_REAL, 8)
        G = [SR(x) for x in gs]
        E = [SR(x) for x in es]
        if o.get("zero"):
            E = [e.subs(dict((SR.var(z), 0) for z in o["zero"])) for e in E]
        verdict = "correct" if _eq(G, E, o) else "wrong"
    except _Slow:
        verdict = "timeout"
    except Exception as exc:
        verdict = "unparsed"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    print(_MARK + json.dumps([key, verdict]))
'''


def sage_run(items, runner, chunk=120, sleep=time.sleep):
    out = {}
    for start in range(0, len(items), chunk):
        part = items[start:start + chunk]
        mark = f"__TOL_{secrets.token_hex(6)}__"
        script = SAGE % {"mark": mark, "items": json.dumps(part), "rel": strict.REL_TOL, "abs": strict.ABS_TOL}
        outages = 0
        while True:
            try:
                stdout, stderr = runner(script)
                down = strict.SAGECELL_DOWN in stdout or strict.SAGECELL_DOWN in stderr
            except RuntimeError as exc:
                if strict.SAGECELL_DOWN not in str(exc):
                    raise
                down = True
            if not down:
                break
            print(f"SageCell unavailable, retrying tolerant chunk (outage {outages + 1})", flush=True)
            sleep(wait_seconds(None, outages, cap=600.0))
            outages += 1
        for line in stdout.splitlines():
            if line.startswith(mark):
                key, verdict = json.loads(line[len(mark):])
                out[key] = verdict
        print(f"  graded {min(start + chunk, len(items))}/{len(items)} comparisons", flush=True)
    return out


# ---------- regrade ----------

def plan(runs, grades, corrections):
    """Python-side verdicts and the Sage comparisons still needed: (direct, items, meta)."""
    direct, items, meta = {}, [], {}
    blank_fix, problem_fix = corrections.get("blanks", {}), corrections.get("problems", {})
    for r in runs:
        uid, got = r["uid"], r.get("answers")
        row = grades[uid]
        if got is None or r.get("error"):
            continue
        expected, q = r.get("expected_answers") or [], r.get("question") or ""
        types, options = r.get("answer_types") or [], r.get("options") or []
        open_blanks = [b["blank"] - 1 for b in row["blanks"] if b["verdict"] != "correct" and b["blank"] - 1 < len(got)]
        if not open_blanks:
            continue
        mapping = renaming(got, expected)
        spec = problem_fix.get(uid, {}).get("proportional_triples")
        if spec and proportional_triples(got, spec):
            for blk in spec["blanks"]:
                for i in blk:
                    direct[f"{uid}#{i}"] = "key correction"
        for i in open_blanks:
            key = f"{uid}#{i + 1}"
            fix = blank_fix.get(key)
            atype = types[i] if i < len(types) else ""
            if empty_correct(got[i], expected[i]):
                direct[key] = "T8"
                continue
            if atype in strict.TEXT_TYPES:
                rule = text_correct(got[i], expected[i], atype, options[i] if i < len(options) else [], fix)
                if rule:
                    direct[key] = rule
                continue
            variants = [(got[i], "")]
            if mapping:
                variants.append((rename(got[i], mapping), "T9"))
            n = 0
            for g, extra in variants:
                for gs, es, opts, rule in math_candidates(g, expected[i], q, fix):
                    ikey = f"{key}|{n}"
                    n += 1
                    items.append([ikey, gs, es, opts])
                    meta[ikey] = (key, "+".join(x for x in (rule, extra) if x))
        for group in permutable_groups(q, len(expected)):
            if not any(i in open_blanks for i in group):
                continue
            for i in group:
                for j in group:
                    if i == j or i >= len(got):
                        continue
                    for gs, es, opts, rule in math_candidates(got[i], expected[j], q, None):
                        ikey = f"{uid}#{i + 1}>{j + 1}|{len(meta)}"
                        items.append([ikey, gs, es, opts])
                        meta[ikey] = (f"{uid}#{i + 1}>{j + 1}", rule + "+T5")
    return direct, items, meta


def apply(runs, grades, direct, verdicts, meta):
    pair_ok, blank_rule = {}, dict(direct)
    for ikey, verdict in verdicts.items():
        target, rule = meta[ikey]
        if verdict != "correct":
            continue
        if ">" in target:
            pair_ok[target] = rule
        else:
            blank_rule.setdefault(target, rule)
    rows = []
    for r in runs:
        uid = r["uid"]
        row = json.loads(json.dumps(grades[uid]))
        ok = {b["blank"] - 1: b["verdict"] == "correct" for b in row["blanks"]}
        for b in row["blanks"]:
            rule = blank_rule.get(f"{uid}#{b['blank']}")
            if b["verdict"] != "correct" and rule:
                b.update(verdict="correct", detail=f"tolerant: {rule}")
                ok[b["blank"] - 1] = True
        for group in permutable_groups(r.get("question") or "", len(row["blanks"])):
            if all(ok.get(i) for i in group):
                continue
            for perm in permutations(group):
                if all(ok.get(i) if i == j else f"{uid}#{i + 1}>{j + 1}" in pair_ok for i, j in zip(group, perm)):
                    for b in row["blanks"]:
                        if b["blank"] - 1 in group and b["verdict"] != "correct":
                            b.update(verdict="correct", detail="tolerant: T5 order")
                    break
        row["n_correct"] = sum(b["verdict"] == "correct" for b in row["blanks"])
        row["all_correct"] = bool(row["blanks"]) and row["n_correct"] == len(row["blanks"])
        rows.append(row)
    return rows


def regrade(out_dir, runner=None, corrections_path=CORRECTIONS):
    if runner is None:
        from sagecell_client import run_sagecell
        runner = lambda script: run_sagecell(script, 900)
    runs = strict.load_runs(out_dir)
    grades = {g["uid"]: g for g in map(json.loads, open(os.path.join(out_dir, "grades.jsonl"), encoding="utf-8"))}
    with open(corrections_path, encoding="utf-8") as fh:
        corrections = json.load(fh)
    direct, items, meta = plan(runs, grades, corrections)
    print(f"{out_dir}: {len(direct)} blanks settled without Sage, {len(items)} Sage comparisons", flush=True)
    verdicts = sage_run(items, runner) if items else {}
    missing = [k for k, *_ in items if k not in verdicts]
    if missing:
        raise SystemExit(f"Sage printed no verdict for {len(missing)} comparisons, e.g. {missing[:3]}")
    rows = apply(runs, grades, direct, verdicts, meta)
    strict.write_grades(rows, os.path.join(out_dir, "grades_tolerant.jsonl"))
    before = sum(g["all_correct"] for g in grades.values())
    after = sum(r["all_correct"] for r in rows)
    print(f"{out_dir}: all-correct problems strict {before}, tolerant {after}", flush=True)
    return rows


def main(argv=None):
    import argparse
    import sys
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+", help="condition output folders holding result.json and grades.jsonl")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    for d in args.dirs:
        regrade(d)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
