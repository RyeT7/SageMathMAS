"""Grader: strict comparison of each blank against its reference answer, then a form-tolerant regrade of the
blanks the strict comparison rejected (rules in docs/GRADER_TOLERANT.md). Reads a condition's result.json files and
writes grades_tolerant.jsonl and grades_tolerant_report.txt next to them.
"""
import collections
import glob
from fractions import Fraction
from itertools import permutations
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
        from main import capture_answers as capture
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
    s = re.sub(r"\\[,;:! ]", " ", s)
    s = re.sub(r"\ba(cos|sin|tan)\(", r"arc\1(", s)
    return s


def norm_keep(s):
    """norm_math without dropping a leading 'y =': equations keep both sides."""
    s = _latex(s).strip().replace("**", "^")
    s = s.replace("[", "(").replace("]", ")").replace("{", "(").replace("}", ")")
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(?<=[(,])[A-Za-z_]\w*:", "", s)
    s = re.sub(r"\|([^|]*)\|", r"abs(\1)", s)
    s = re.sub(r"\bln\(", "log(", s)
    s = re.sub(r"\*?d(?:t|x|y|z|s|r|u|v|theta)$", "", s)
    # 6t^5 is 6*t^5, but 1e-5 stays a number and x2 a name
    return re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)(?![eE][+-]?\d)(?=[A-Za-z(])", r"\1*", s)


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


def main_equation(s):
    """The equation of '(implicit equation, condition, ...)', else None. The conditions may only bound a variable
    or fix it at a constant, so a list of several solutions is never cut down to its first one."""
    first, *rest = split_top(s) or [""]
    if not rest or not equation(first) or len(set(identifiers(first))) < 2:
        return None
    for part in rest:
        fixes = re.fullmatch(r"([A-Za-z_]\w*)==?(.+)", part)
        if not re.search(r"[<>]", part) and not (fixes and not identifiers(fixes.group(2))):
            return None
    return first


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
    parts = split_top(norm(s))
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
        wrapped = inner if inner.startswith("abs(") and _balanced(inner[4:-1]) else f"abs({inner})"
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
    if letter_set(exp) is not None:
        listed = re.fullmatch(r"[\[({](.*)[\])}]", g)
        if listed and letter_set(re.sub(r"['\"]", "", listed.group(1))) is not None:
            return re.sub(r"['\"]", "", listed.group(1)).strip()
        m = LEADING_LETTER.match(g + " ")
        if m and len(letter_set(exp)) == 1:
            return m.group(1)
        joined = re.sub(r"\s*(?:\band\b|&)\s*", ",", g)
        if letter_set(joined) is not None:
            return joined
    return g


# ---------- T5 order ----------

def permutable_groups(question, n_blanks):
    q = question or ""
    groups = []
    for m in re.finditer(r"\[ANS\]\s*\+\s*\[ANS\]", q):
        first = q[:m.start()].count("[ANS]")
        groups.append([first, first + 1])
    if re.search(r"\bbasis\b", q, re.I) and not basis_blocks(q) and n_blanks >= 2:
        groups.append(list(range(n_blanks)))
    return [g for g in groups if max(g) < n_blanks]


def limit_pairs(question):
    """Blanks printed as '[ANS] \\int [ANS]': the page does not say which one is the upper limit."""
    q = question or ""
    starts = [q[:m.start()].count("[ANS]") for m in re.finditer(r"\[ANS\]\s*\\int\s*\[ANS\]", q)]
    return [(i, i + 1) for i in starts]


# ---------- T9 renaming ----------

NAME = re.compile(r"[A-Za-z_]\w*")


def renaming(got, expected):
    """Map the answer's free parameters to the key's: by the blanks that hold only a parameter if those name
    them all, else in order of first appearance."""
    key_ids = {t for s in expected for t in identifiers(norm(s))}
    held = [(norm(g), norm(e)) for g, e in zip(got, expected)]
    held = {(g, e) for g, e in held if identifiers(g) == [g] and identifiers(e) == [e] and g not in key_ids
            and NAME.fullmatch(g) and NAME.fullmatch(e)}
    if len({g for g, _ in held}) != len(held) or len({e for _, e in held}) != len(held):
        return None
    if held and {t for s in got for t in identifiers(norm(s))} - key_ids == {g for g, _ in held}:
        return dict(held)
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

BASIS_QUESTION = re.compile(r"\bfind\s+(?:a|any)\s+basis\b|\bbasis\b.{0,40}?\s+(?:for|of)\b", re.I | re.S)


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
            out.append((split_top(ga), split_top(ek), opts, "+".join(rules + ["T1"])))
            if BASIS_QUESTION.search(question or "") and not basis_blocks(question):
                out.append(([ga], [ek], {"ratio": True}, "+".join(rules + ["T12"])))
            main = main_equation(norm_keep(a)) if len(split_top(ek)) == 1 else None
            ge, ke = equation(main or norm_keep(a)), equation(norm_keep(k))
            if ge or ke:
                lhs, rhs = ge or norm(a), ke or norm(k)
                out.append(([lhs], [rhs], {"ratio": True}, "+".join(rules + ["T2"])))
    family = (correction or {}).get("family")
    if family:
        out.append((split_top(norm(got)), [norm(family)],
                    {"fit": correction["fit"], "nonzero": correction.get("nonzero", [])}, "key correction"))
    return out


def text_correct(got, exp, atype, options, correction):
    keys = [exp] + (correction or {}).get("keys", [])
    g = choice_text(got, exp)
    for k in keys:
        if text_verdict(g, k, atype, options) == "correct":
            return "T4" if k == exp else "key correction"
        if equation(norm_keep(g)) and norm(g) == norm(k):
            return "T2" if k == exp else "key correction"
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
def _real(e, sub):
    try:
        z = complex(_num(e.subs(sub)))
    except (ValueError, ArithmeticError):  # e.g. a negative number to a fractional power
        return None
    return z.real if abs(z.imag) <= 1e-9 * max(1.0, abs(z.real)) and abs(z.real) < 1e300 else None
def _real_domain_close(a, b, tol, consts):
    # both sides leave the reals on the default points: compare where they are real, on the same domain
    vs = _vs(a, b)
    if not vs:
        return False
    rng = random.Random(int(5))
    hits = 0
    for i in range(120):
        lo, hi = (0.3, 1.7) if i < 20 else (-30, 30)
        sub = dict((v, _sample(v, rng, consts) if str(v) in ("n", "k", "m", "j") else RDF(rng.uniform(lo, hi))) for v in vs)
        x, y = _real(a, sub), _real(b, sub)
        if x is None and y is None:
            continue
        if x is None or y is None or abs(x - y) > max(_REL * abs(y), tol):
            return False
        hits += abs(y) > 1e-4
    return hits >= 8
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
    try:
        if _real_domain_close(a, b, o.get("abs") or _ABS, consts):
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
        script = SAGE % {"mark": mark, "items": json.dumps(part), "rel": REL_TOL, "abs": ABS_TOL}
        outages = 0
        while True:
            try:
                stdout, stderr = runner(script)
                down = SAGECELL_DOWN in stdout or SAGECELL_DOWN in stderr
            except RuntimeError as exc:
                if SAGECELL_DOWN not in str(exc):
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
            if atype in TEXT_TYPES:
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
                    if atype == "UOL" and "ratio" not in opts:
                        opts = dict(opts, unordered=True)
                    items.append([ikey, gs, es, opts])
                    meta[ikey] = (key, "+".join(x for x in (rule, extra) if x))
        for group in permutable_groups(q, len(expected)) + limit_pairs(q):
            if max(group) >= len(expected) or not any(i in open_blanks for i in group):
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
        swaps = limit_pairs(r.get("question"))
        flat = [i for pair in swaps for i in pair]
        # upper limit first is a reading of the layout only when every integral is written that way
        if swaps and not all(ok.get(i) for i in flat) and all(
                f"{uid}#{i + 1}>{j + 1}" in pair_ok and f"{uid}#{j + 1}>{i + 1}" in pair_ok for i, j in swaps):
            for b in row["blanks"]:
                if b["blank"] - 1 in flat and b["verdict"] != "correct":
                    b.update(verdict="correct", detail="tolerant: T10 limits")
        row["n_correct"] = sum(b["verdict"] == "correct" for b in row["blanks"])
        row["all_correct"] = bool(row["blanks"]) and row["n_correct"] == len(row["blanks"])
        rows.append(row)
    return rows


def regrade(rows, runs, runner=None, corrections_path=CORRECTIONS, label=""):
    """Tolerant pass over the strict rows: returns rows with the blanks the tolerant rules accept marked correct."""
    if runner is None:
        from sagecell_client import run_sagecell
        runner = lambda script: run_sagecell(script, 900)
    grades = {g["uid"]: g for g in rows}
    with open(corrections_path, encoding="utf-8") as fh:
        corrections = json.load(fh)
    direct, items, meta = plan(runs, grades, corrections)
    print(f"{label}: {len(direct)} blanks settled without Sage, {len(items)} Sage comparisons", flush=True)
    verdicts = sage_run(items, runner) if items else {}
    missing = [k for k, *_ in items if k not in verdicts]
    if missing:
        raise SystemExit(f"Sage printed no verdict for {len(missing)} comparisons, e.g. {missing[:3]}")
    return apply(runs, grades, direct, verdicts, meta)


def grade_dir(out_dir, runner=None, adjudications=None):
    """Strict stage then tolerant stage for one condition folder; writes grades_tolerant.jsonl and the report."""
    runs = load_runs(out_dir)
    unreachable = recapture(out_dir, runs)
    strict_rows = grade(runs, runner=runner, adjudications=adjudications)
    rows = regrade(strict_rows, runs, runner=runner, label=out_dir)
    write_grades(rows, os.path.join(out_dir, "grades_tolerant.jsonl"))
    before = sum(g["all_correct"] for g in strict_rows)
    after = sum(r["all_correct"] for r in rows)
    print(f"{out_dir}: all-correct problems strict stage {before}, tolerant {after}", flush=True)
    return rows, unreachable


def main(argv=None):
    import argparse
    import sys
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join("out", "batch", "sample100"))
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    rows, unreachable = grade_dir(args.out)
    text = report(rows)
    with open(os.path.join(args.out, "grades_tolerant_report.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")
    print(text)
    print(f"\nwritten: {os.path.join(args.out, 'grades_tolerant.jsonl')} and "
          f"{os.path.join(args.out, 'grades_tolerant_report.txt')}")
    if unreachable:
        print(f"SageCell unreachable, answers still missing for: {', '.join(unreachable)}; rerun grade_tolerant later")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
