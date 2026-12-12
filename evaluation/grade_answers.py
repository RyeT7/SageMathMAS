import collections
import glob
from fractions import Fraction
import json
import os
import re
import secrets
import time

from evaluation.retry import wait_seconds

REL_TOL = 1e-3
ABS_TOL = 1e-6
TEXT_TYPES = ("MCS", "MCM", "TF", "OE")
INFINITY = {"inf": "oo", "+inf": "oo", "infinity": "oo", "+infinity": "oo", "oo": "oo", "+oo": "oo",
            "-inf": "-oo", "-infinity": "-oo", "-oo": "-oo"}
TRUTH = {"t": "true", "true": "true", "f": "false", "false": "false"}


SAGECELL_DOWN = "Kernel execution failed"


def load_runs(out_dir):
    runs = []
    for path in sorted(glob.glob(os.path.join(out_dir, "*", "result.json"))):
        with open(path, encoding="utf-8") as fh:
            runs.append(json.load(fh))
    return runs


def recapture(out_dir, runs, capture=None):
    """Read ANSWERS again where SageCell was unreachable at capture time; returns the uids it still could not read."""
    if capture is None:
        from main_v4 import capture_answers as capture
    still = []
    for r in runs:
        notebook = os.path.join(out_dir, r["uid"], "notebook.ipynb")
        if r.get("answers") is not None or SAGECELL_DOWN not in (r.get("answers_error") or "") \
                or not os.path.exists(notebook):
            continue
        got = capture(notebook)
        r.update(answers=got["answers"], answers_error=got["error"], answers_recaptured=True)
        with open(os.path.join(out_dir, r["uid"], "result.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(r, fh, indent=2, ensure_ascii=False)
        if SAGECELL_DOWN in (got["error"] or ""):
            still.append(r["uid"])
    return still


def norm_text(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def norm_math(s):
    s = str(s).strip().replace("**", "^")
    s = s.replace("[", "(").replace("]", ")").replace("{", "(").replace("}", ")")
    s = re.sub(r"\s+", "", s)
    # a point given as a solution dict, {x: 0, y: 0}, keeps only its values
    s = re.sub(r"(?<=[(,])[A-Za-z_]\w*:", "", s)
    s = re.sub(r"\|([^|]*)\|", r"abs(\1)", s)
    s = re.sub(r"\bln\(", "log(", s)
    s = re.sub(r"^[A-Za-z_]\w*(\([A-Za-z_]\w*\))?={1,2}(?!=)", "", s)
    return s


def split_top(s):
    s = s.strip()
    while len(s) >= 2 and s[0] == "(" and s[-1] == ")" and _balanced(s[1:-1]):
        inner = s[1:-1]
        if "," not in _top_level(inner):
            break
        s = inner
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p for p in parts if p != ""]


def _balanced(s):
    depth = 0
    for ch in s:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if depth < 0:
            return False
    return depth == 0


def _top_level(s):
    depth, out = 0, ""
    for ch in s:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        out += ch if depth == 0 else ""
    return out


SYMBOLS = {"pinf": "+inf", "+infinity": "+inf", "infinity": "+inf", "inf": "+inf", "+inf": "+inf", "oo": "+inf",
           "+oo": "+inf", "minf": "-inf", "-infinity": "-inf", "-inf": "-inf", "-oo": "-inf",
           "dne": "dne", "does not exist": "dne"}
STEMS = {"infinitely": "infinite", "infinity": "infinite"}
MIN_SIMILARITY = 0.5
MIN_MARGIN = 0.2


def symbol(s):
    return SYMBOLS.get(re.sub(r"\s+", " ", str(s).strip().lower()))


def _stem(word):
    word = STEMS.get(word, word)
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def tokens(s):
    return [_stem(w) for w in norm_text(s).split()]


def similarity(a, b):
    sa, sb = set(tokens(a)), set(tokens(b))
    return len(sa & sb) / len(sa | sb) if sa | sb else 0.0


def _negated(text):
    return bool(re.search(r"\bnot\b|n't\b", str(text).lower()))


def resolve_choice(text, options):
    t = str(text).strip()
    options = [str(o) for o in options or []]
    if not options:
        return t
    if re.fullmatch(r"[A-Za-z]", t) and ord(t.upper()) - 65 < len(options):
        return options[ord(t.upper()) - 65]
    n = norm_text(t)
    for pick in (
        [o for o in options if norm_text(o) == n],
        [o for o in options if symbol(t) and symbol(o) == symbol(t)],
        [o for o in options if len(n) >= 6 and norm_text(o).startswith(n)],
        [o for o in options if n and n in norm_text(o) and _negated(o) == _negated(t)],
    ):
        if len(pick) == 1:
            return pick[0]
    if n in ("yes", "no") and len(options) == 2 and sum(map(_negated, options)) == 1:
        return next(o for o in options if _negated(o) == (n == "no"))
    scored = sorted(((similarity(t, o), o) for o in options), reverse=True)
    if scored[0][0] >= MIN_SIMILARITY and (len(scored) == 1 or scored[0][0] - scored[1][0] >= MIN_MARGIN):
        return scored[0][1]
    return t


def match_option(got, options):
    return resolve_choice(got, options)


def same_text(a, b):
    if norm_text(a) == norm_text(b):
        return True
    if symbol(a) and symbol(a) == symbol(b):
        return True
    return bool(tokens(a)) and sorted(tokens(a)) == sorted(tokens(b))


LETTERS = re.compile(r"[A-Z](?:[\s,;]*[A-Z])*")


def letter_set(s):
    """'B, C, F, J' and 'BCFJ' are the same multi-choice answer; None when s is not a list of option letters."""
    return sorted(re.sub(r"[^A-Z]", "", s)) if LETTERS.fullmatch(str(s).strip()) else None


def text_verdict(got, exp, answer_type, options):
    if same_text(got, exp):
        return "correct"
    if answer_type == "TF":
        first = (tokens(got) or [""])[0]
        g, e = TRUTH.get(first, first), TRUTH.get(norm_text(exp), norm_text(exp))
        return "correct" if g == e else "wrong"
    if answer_type == "MCM":
        gl, el = letter_set(got), letter_set(exp)
        if gl is not None and el is not None:
            return "correct" if gl == el else "wrong"
        g, e = norm_text(resolve_choice(got, options)), norm_text(resolve_choice(exp, options))
        return "correct" if sorted(g.split()) == sorted(e.split()) else "wrong"
    return "correct" if same_text(resolve_choice(got, options), resolve_choice(exp, options)) else "wrong"


UNIT_AFTER = re.compile(r"(?<=[0-9A-Za-z_)])([ijk])(?=$|[+\-),])")
UNIT_ALONE = re.compile(r"(?<![A-Za-z0-9_])([ijk])(?=$|[+\-),])")


def vector_form(s):
    protected = re.sub(r"\bpi\b", "_PI_", s)
    if not re.search(r"[ijk](?=$|[+\-),])", protected):
        return None
    out = UNIT_ALONE.sub(r"_v\1", UNIT_AFTER.sub(r"*_v\1", protected))
    return out.replace("_PI_", "pi") if "_v" in out else None


def vector_parts(gs, es):
    gv, ev = vector_form(gs), vector_form(es)
    gp, ep = split_top(gs), split_top(es)
    if gv and ev:
        units = lambda s: len(set(re.findall(r"_v([ijk])", s)))
        return (["__VEC__", gv], ["__VEC__", ev]) if units(gv) >= 2 and units(ev) >= 2 else None
    if ev and 2 <= len(gp) <= 3:
        return gp, ["__VEC__", ev]
    if gv and 2 <= len(ep) <= 3:
        return ["__VEC__", gv], ep
    return None


def build_items(runs):
    items, text = [], {}
    for r in runs:
        expected = r.get("expected_answers") or []
        got = r.get("answers")
        types = r.get("answer_types") or []
        options = r.get("options") or []
        for i, exp in enumerate(expected):
            key = f"{r['uid']}#{i + 1}"
            atype = types[i] if i < len(types) else ""
            if r.get("error") or got is None:
                text[key] = "no_answer"
                continue
            if i >= len(got):
                text[key] = "no_answer"
                continue
            g = got[i]
            if atype in TEXT_TYPES:
                text[key] = text_verdict(g, exp, atype, options[i] if i < len(options) else [])
                continue
            gs, es = norm_math(g), norm_math(exp)
            if len(split_top(es)) == 1 and THOUSANDS.fullmatch(gs):
                gs = gs.replace(",", "")
            if "=" not in es:
                # blanks printed as "[ANS] = 0" are often answered "lhs == 0"
                gs = re.sub(r"(?<![<>!=])==?0$", "", gs) or gs
            gi, ei = INFINITY.get(gs.lower()), INFINITY.get(es.lower())
            if gi or ei or es.lower() in ("dne", "none") or gs.lower() in ("dne", "none"):
                text[key] = "correct" if (gi or gs.lower()) == (ei or es.lower()) else "wrong"
                continue
            if gs == es:
                text[key] = "correct"
                continue
            plain = [split_top(gs), split_top(es)]
            vec = vector_parts(gs, es)
            items.append([key] + (list(vec) if vec else plain) + [atype == "UOL"] + plain)
    return items, text


THOUSANDS = re.compile(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?")
BLOCK = re.compile(r"\\lbrace(.*?)\\rbrace", re.S)
ARRAY = re.compile(r"\\begin\s*\{array\}\{[^}]*\}(.*?)\\end\{array\}", re.S)
ADJUDICATIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "adjudications.json")


def basis_blocks(question):
    """(index of first blank, vector length, vector count) for each {column vector, ...} set in a basis question."""
    if not re.search(r"\bbas(is|es)\b", question, re.I):
        return []
    out = []
    for m in BLOCK.finditer(question):
        dims = [a.count("[ANS]") for a in ARRAY.findall(m.group(1))]
        if dims and len(set(dims)) == 1 and sum(dims) == m.group(1).count("[ANS]"):
            out.append((question[:m.start()].count("[ANS]"), dims[0], len(dims)))
    return out


def _rank(rows):
    rows, rank = [list(r) for r in rows], 0
    for c in range(len(rows[0]) if rows else 0):
        pivot = next((i for i in range(rank, len(rows)) if rows[i][c] != 0), None)
        if pivot is None:
            continue
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        for i in range(len(rows)):
            if i != rank and rows[i][c] != 0:
                f = rows[i][c] / rows[rank][c]
                rows[i] = [a - f * b for a, b in zip(rows[i], rows[rank])]
        rank += 1
    return rank


def same_basis(got, exp, dim):
    """True when the flat entry lists hold independent vectors of length dim spanning the same space."""
    try:
        vecs = [[[Fraction(re.sub(r"\s+", "", x)) for x in flat[i:i + dim]] for i in range(0, len(flat), dim)]
                for flat in (got, exp)]
    except (ValueError, ZeroDivisionError):
        return False
    g, e = vecs
    return _rank(g) == _rank(e) == len(e) == len(g) and _rank(g + e) == len(e)


def row_space_blocks(question):
    """(index of first blank, row length, row count) for each [ANS] matrix in a question asking for a row space."""
    if not re.search(r"\brow\s+space\b", question, re.I):
        return []
    out = []
    for m in ARRAY.finditer(question):
        rows = [r.count("[ANS]") for r in re.split(r"\\\\|\\cr\b", m.group(1)) if "[ANS]" in r]
        if rows and len(set(rows)) == 1 and sum(rows) == m.group(1).count("[ANS]"):
            out.append((question[:m.start()].count("[ANS]"), rows[0], len(rows)))
    return out


def _rows(flat, dim):
    return [[Fraction(re.sub(r"\s+", "", x)) for x in flat[i:i + dim]] for i in range(0, len(flat), dim)]


def same_row_space(got, exp, dim):
    """True when the two flat matrices (dim entries per row) have the same row space."""
    try:
        g, e = _rows(got, dim), _rows(exp, dim)
    except (ValueError, ZeroDivisionError):
        return False
    return _rank(g) == _rank(e) == _rank(g + e)


def span_verdicts(run):
    """Blanks of basis sets or row-space matrices that span the same space as the key: neither is unique."""
    got, out = run.get("answers"), {}
    if run.get("error") or got is None:
        return out
    expected = run.get("expected_answers") or []
    question = run.get("question") or ""
    checks = ([(b, same_basis, "same span as the key") for b in basis_blocks(question)]
              + [(b, same_row_space, "same row space as the key") for b in row_space_blocks(question)])
    for (start, dim, count), same, why in checks:
        stop = start + dim * count
        if stop <= min(len(got), len(expected)) and same(got[start:stop], expected[start:stop], dim):
            out.update({f"{run['uid']}#{i + 1}": ("correct", why) for i in range(start, stop)})
    return out


def load_adjudications(path=ADJUDICATIONS):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def adjudicate(run, verdicts, adjudications):
    """Hand-reviewed blanks: flips a wrong verdict to correct only for the exact answer text that was reviewed."""
    for i, got in enumerate(run.get("answers") or []):
        key = f"{run['uid']}#{i + 1}"
        entry = adjudications.get(key)
        if entry and "with_answers" in entry and run.get("answers") != entry["with_answers"]:
            continue
        if entry and verdicts.get(key, ("",))[0] == "wrong" and got in entry["accept"]:
            verdicts[key] = ("correct", "adjudicated: " + entry["reason"])


SAGE_GRADER = r'''
import json, signal, random, re
_MARK = %(mark)r
_ITEMS = json.loads(%(items)r)
_REL, _ABS = %(rel)r, %(abs)r
_UNITS = ('_vi', '_vj', '_vk')
class _Slow(Exception):
    pass
def _alarm(*a):
    raise _Slow()
signal.signal(signal.SIGALRM, _alarm)
def _num(z):
    return CDF(z)
def _sample(v, rng):
    return Integer(rng.randint(1, 9)) if str(v) in ("n", "k", "m", "j") else RDF(rng.uniform(0.3, 1.7))
def _numeric_close(a, b, seed):
    vs = sorted(set(a.variables()) | set(b.variables()), key=str)
    rng = random.Random(int(seed))
    for _ in range(5 if vs else 1):
        sub = dict((v, _sample(v, rng)) for v in vs)
        x, y = _num(a.subs(sub)), _num(b.subs(sub))
        if abs(x - y) > max(_REL * abs(y), _ABS):
            return False
    return True
def _const_like(v):
    return re.match(r'^(C|c|K)_?[0-9]*$', str(v)) is not None
def _same_family(a, b):
    va, vb = set(a.variables()), set(b.variables())
    ca = sorted([v for v in va if _const_like(v) or v not in vb], key=str)
    cb = sorted([v for v in vb if _const_like(v) or v not in va], key=str)
    shared = sorted((va | vb) - set(ca) - set(cb), key=str)
    # with no shared variable every symbol counts as a constant and the refit matches anything
    if not ca or len(ca) != len(cb) or not shared:
        return False
    from scipy.optimize import least_squares
    rng = random.Random(int(7))
    fixed = dict((v, RDF(rng.uniform(0.3, 1.7))) for v in ca)
    A = a.subs(fixed)
    pts = [dict((v, _sample(v, rng)) for v in shared) for _ in range(len(cb) + 4)]
    fa = [complex(_num(A.subs(p))) for p in pts]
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
            bc = b.subs(dict(zip(cb, [RDF(t) for t in fit.x])))
            return _numeric_close(A, bc, 99)
    return False
def _close(a, b):
    try:
        if bool((a - b).simplify_full() == 0):
            return True
    except Exception:
        pass
    try:
        if _numeric_close(a, b, 2026):
            return True
    except (TypeError, ValueError, ArithmeticError):
        pass
    if _same_family(a, b):
        _REFIT[0] = True
        return True
    return False
def _vector(s, n):
    e = SR(s).expand()
    units = [SR.var(u) for u in _UNITS]
    comps = [e.coefficient(u) for u in units]
    rest = (e - sum(c * u for c, u in zip(comps, units))).expand()
    if not bool(rest == 0) or any(not bool(c == 0) for c in comps[n:]):
        return None
    return comps[:n]
def _sides(gs, es):
    n = 3
    for p in (gs, es):
        if p[:1] != ['__VEC__']:
            n = len(p)
    G = _vector(gs[1], n) if gs[:1] == ['__VEC__'] else [SR(g) for g in gs]
    E = _vector(es[1], n) if es[:1] == ['__VEC__'] else [SR(e) for e in es]
    return G, E
def _eq(gs, es, unordered, plain_g, plain_e):
    G, E = _sides(gs, es)
    if G is None or E is None:
        G, E = [SR(g) for g in plain_g], [SR(e) for e in plain_e]
    if len(G) != len(E):
        return False
    if not unordered:
        return all(_close(a, b) for a, b in zip(G, E))
    left = list(G)
    for b in E:
        hit = next((a for a in left if _close(a, b)), None)
        if hit is None:
            return False
        left.remove(hit)
    return True
_REFIT = [False]
for key, gs, es, unordered, plain_g, plain_e in _ITEMS:
    _REFIT[0] = False
    try:
        signal.setitimer(signal.ITIMER_REAL, 8)
        verdict = "correct" if _eq(gs, es, unordered, plain_g, plain_e) else "wrong"
        detail = "matched after refitting arbitrary constants" if verdict == "correct" and _REFIT[0] else ""
    except _Slow:
        verdict, detail = "unparsed", "timeout"
    except Exception as exc:
        verdict, detail = "unparsed", type(exc).__name__ + ": " + str(exc)[:120]
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    print(_MARK + json.dumps([key, verdict, detail]))
'''


def sage_script(items, mark):
    return SAGE_GRADER % {"mark": mark, "items": json.dumps(items), "rel": REL_TOL, "abs": ABS_TOL}


def parse_output(stdout, mark):
    out = {}
    for line in stdout.splitlines():
        if line.startswith(mark):
            key, verdict, detail = json.loads(line[len(mark):])
            out[key] = (verdict, detail)
    return out


MISSING_RETRIES = 3


def run_chunk(part, runner, sleep):
    """Run one grader chunk. A SageCell outage (run_sagecell raises "Kernel execution failed ...") is retried
    forever with capped backoff; a key the grader itself did not print is retried MISSING_RETRIES times."""
    mark = f"__GRADE_{secrets.token_hex(6)}__"
    script = sage_script(part, mark)
    outages = missing_runs = 0
    while True:
        try:
            stdout, stderr = runner(script)
            down = SAGECELL_DOWN in stdout or SAGECELL_DOWN in stderr
        except RuntimeError as exc:
            if SAGECELL_DOWN not in str(exc):
                raise
            down = True
        if down:
            print(f"SageCell unavailable, retrying grader chunk (outage {outages + 1})")
            sleep(wait_seconds(None, outages, cap=600.0))
            outages += 1
            continue
        got = parse_output(stdout, mark)
        if all(key in got for key, *_ in part) or missing_runs == MISSING_RETRIES:
            return got
        missing_runs += 1


def grade(runs, runner=None, chunk=150, timeout=900, sleep=time.sleep, adjudications=None):
    if runner is None:
        from sagecell_client import run_sagecell
        runner = lambda script: run_sagecell(script, timeout)
    items, text = build_items(runs)
    verdicts = {k: (v, "") for k, v in text.items()}
    for start in range(0, len(items), chunk):
        part = items[start:start + chunk]
        got = run_chunk(part, runner, sleep)
        for key, *_ in part:
            verdicts[key] = got.get(key, ("unparsed", "no grader output"))
    if adjudications is None:
        adjudications = load_adjudications()
    for r in runs:
        verdicts.update(span_verdicts(r))
        adjudicate(r, verdicts, adjudications)
    rows = []
    for r in runs:
        expected = r.get("expected_answers") or []
        blanks = []
        for i, exp in enumerate(expected):
            key = f"{r['uid']}#{i + 1}"
            verdict, detail = verdicts[key]
            got = (r.get("answers") or [None] * len(expected))
            blanks.append({"blank": i + 1, "type": (r.get("answer_types") or [""] * len(expected))[i],
                           "got": got[i] if i < len(got) else None, "expected": exp,
                           "verdict": verdict, "detail": detail})
        n_ok = sum(b["verdict"] == "correct" for b in blanks)
        rows.append({"uid": r["uid"], "subject": r.get("subject"), "topic": r.get("topic"),
                     "technical_status": r.get("technical_status"), "pedagogical_status": r.get("pedagogical_status"),
                     "math_verdict": r.get("math_verdict"), "n_blanks": len(blanks), "n_correct": n_ok,
                     "all_correct": bool(blanks) and n_ok == len(blanks), "blanks": blanks})
    return rows


def write_grades(rows, path):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def table(rows, by):
    groups = collections.defaultdict(list)
    for r in rows:
        groups[by(r)].append(r)
    lines = [f"{'group':45s} {'problems':>8s} {'all blanks ok':>14s} {'blanks ok':>12s}"]
    for key in sorted(groups, key=str):
        g = groups[key]
        nb = sum(r["n_blanks"] for r in g)
        ok = sum(r["n_correct"] for r in g)
        full = sum(r["all_correct"] for r in g)
        lines.append(f"{str(key)[:45]:45s} {len(g):8d} {full:6d} ({100 * full / len(g):5.1f}%)"
                     f" {ok:4d}/{nb:<4d}({100 * ok / nb if nb else 0:5.1f}%)")
    return "\n".join(lines)


def report(rows):
    blanks = [b for r in rows for b in r["blanks"]]
    counts = collections.Counter(b["verdict"] for b in blanks)
    full = sum(r["all_correct"] for r in rows)
    out = [
        f"problems: {len(rows)}, all blanks correct: {full} ({100 * full / len(rows):.1f}%)",
        f"blanks: {len(blanks)}, " + ", ".join(f"{k} {v}" for k, v in counts.most_common()),
        f"tolerance: relative {REL_TOL}, absolute {ABS_TOL}",
        "", "By subject", table(rows, lambda r: r["subject"]),
        "", "By technical_status", table(rows, lambda r: r["technical_status"]),
        "", "By math_verdict", table(rows, lambda r: r["math_verdict"]),
        "", "By technical_status / pedagogical_status",
        table(rows, lambda r: f"{r['technical_status']} / {r['pedagogical_status']}"),
        "", "Blanks not graded correct",
    ]
    for r in rows:
        for b in r["blanks"]:
            if b["verdict"] != "correct":
                out.append(f"  {r['uid']} ({b['blank']}) {b['type']} {b['verdict']}: got {str(b['got'])[:80]!r} "
                           f"expected {str(b['expected'])[:80]!r} {b['detail'][:80]}")
    return "\n".join(out)


def main(argv=None):
    import argparse
    import sys
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("out", "batch", "sample100"))
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    runs = load_runs(args.out)
    unreachable = recapture(args.out, runs)
    rows = grade(runs)
    write_grades(rows, os.path.join(args.out, "grades.jsonl"))
    text = report(rows)
    with open(os.path.join(args.out, "grades_report.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")
    print(text)
    print(f"\nwritten: {os.path.join(args.out, 'grades.jsonl')} and {os.path.join(args.out, 'grades_report.txt')}")
    if unreachable:
        print(f"SageCell unreachable, answers still missing for: {', '.join(unreachable)}; rerun grade_answers later")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
