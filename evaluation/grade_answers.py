import collections
import glob
import json
import os
import re
import secrets

REL_TOL = 1e-3
ABS_TOL = 1e-6
TEXT_TYPES = ("MCS", "MCM", "TF", "OE")
INFINITY = {"inf": "oo", "+inf": "oo", "infinity": "oo", "+infinity": "oo", "oo": "oo", "+oo": "oo",
            "-inf": "-oo", "-infinity": "-oo", "-oo": "-oo"}
TRUTH = {"t": "true", "true": "true", "f": "false", "false": "false"}


def load_runs(out_dir):
    runs = []
    for path in sorted(glob.glob(os.path.join(out_dir, "*", "result.json"))):
        with open(path, encoding="utf-8") as fh:
            runs.append(json.load(fh))
    return runs


def norm_text(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def norm_math(s):
    s = str(s).strip().replace("**", "^")
    s = s.replace("[", "(").replace("]", ")").replace("{", "(").replace("}", ")")
    s = re.sub(r"\s+", "", s)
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


def match_option(got, options):
    g = norm_text(got)
    exact = [o for o in options or [] if norm_text(o) == g]
    if len(exact) == 1:
        return exact[0]
    inside = [o for o in options or [] if g and g in norm_text(o)]
    return inside[0] if len(inside) == 1 else got


def text_verdict(got, exp, answer_type, options):
    if norm_text(got) == norm_text(exp):
        return "correct"
    if answer_type in ("MCS", "MCM"):
        letter = str(got).strip().upper()
        if options and re.fullmatch(r"[A-Z]", letter) and ord(letter) - 65 < len(options):
            got = options[ord(letter) - 65]
        else:
            got = match_option(got, options)
    g, e = norm_text(got), norm_text(exp)
    if answer_type == "TF":
        g, e = TRUTH.get(g, g), TRUTH.get(e, e)
    if answer_type == "MCM":
        return "correct" if sorted(g.split()) == sorted(e.split()) else "wrong"
    return "correct" if g == e else "wrong"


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
            gi, ei = INFINITY.get(gs.lower()), INFINITY.get(es.lower())
            if gi or ei or es.lower() in ("dne", "none") or gs.lower() in ("dne", "none"):
                text[key] = "correct" if (gi or gs.lower()) == (ei or es.lower()) else "wrong"
                continue
            if gs == es:
                text[key] = "correct"
                continue
            items.append([key, split_top(gs), split_top(es), atype == "UOL"])
    return items, text


SAGE_GRADER = r'''
import json, signal, random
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
def _close(a, b):
    try:
        if bool((a - b).simplify_full() == 0):
            return True
    except Exception:
        pass
    vs = sorted(set(a.variables()) | set(b.variables()), key=str)
    rng = random.Random(int(2026))
    for _ in range(5 if vs else 1):
        sub = dict((v, Integer(rng.randint(1, 9)) if str(v) in ("n", "k", "m", "j") else RDF(rng.uniform(0.3, 1.7)))
                   for v in vs)
        x, y = _num(a.subs(sub)), _num(b.subs(sub))
        if abs(x - y) > max(_REL * abs(y), _ABS):
            return False
    return True
def _eq(gs, es, unordered):
    if len(gs) != len(es):
        return False
    G = [SR(g) for g in gs]
    E = [SR(e) for e in es]
    if not unordered:
        return all(_close(a, b) for a, b in zip(G, E))
    left = list(G)
    for b in E:
        hit = next((a for a in left if _close(a, b)), None)
        if hit is None:
            return False
        left.remove(hit)
    return True
for key, gs, es, unordered in _ITEMS:
    try:
        signal.setitimer(signal.ITIMER_REAL, 8)
        verdict = "correct" if _eq(gs, es, unordered) else "wrong"
        detail = ""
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


def grade(runs, runner=None, chunk=150, timeout=900):
    if runner is None:
        from sagecell_client import run_sagecell
        runner = lambda script: run_sagecell(script, timeout)
    items, text = build_items(runs)
    verdicts = {k: (v, "") for k, v in text.items()}
    for start in range(0, len(items), chunk):
        part = items[start:start + chunk]
        mark = f"__GRADE_{secrets.token_hex(6)}__"
        stdout, _ = runner(sage_script(part, mark))
        got = parse_output(stdout, mark)
        for key, *_ in part:
            verdicts[key] = got.get(key, ("unparsed", "no grader output"))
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
    rows = grade(load_runs(args.out))
    write_grades(rows, os.path.join(args.out, "grades.jsonl"))
    text = report(rows)
    with open(os.path.join(args.out, "grades_report.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")
    print(text)
    print(f"\nwritten: {os.path.join(args.out, 'grades.jsonl')} and {os.path.join(args.out, 'grades_report.txt')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
