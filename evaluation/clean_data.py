import argparse
import collections
import glob
import hashlib
import json
import os
import re

VARIANTS = ("v1", "v2", "v3")

SCRAPE_ARTIFACTS = {
    "row_op_residue": r"-3\*R1\+R3",
    "arrow_residue": r"⇒\s*⇒",
    "matching_residue": r"\[ANS\]GHHII|GHHII",
    "mask_residue": r"\*{6,}",
    "js_residue": r"canopen\(|sagecell|\\\$\(\s*function|\\\$\(\"#",
    "embedded_program": r"def record_answer|html\('<input",
    "html_markup": r"<\s*/?\s*(input|span|div|script|img|select|option|table|td|tr)\b",
}

NEEDS_VISUAL = (
    r"shown below|shown above|graph below|graph above|pictured|the figure|in the figure|figure below|"
    r"the picture|the graph shown|from the graph|the given graph|image below|diagram below|"
    r"graph of f is given|graph of the function shown"
)

PROSE_REQUEST = r"in your own words|describe in words|write (three|two|a few|several)[\w\s]*sentences|on a sheet of paper"

GENERIC_KEYWORDS = {
    "calculus", "multivariable", "financial mathematics", "number theory", "linear algebra", "algebra",
    "mathematics", "math", "functions", "function", "derivative", "integral", "integration",
    "differentiation", "limit", "vector", "matrix", "single variable", "precalculus",
    "mathematics for business", "graph", "graphs", "differential equation", "differential equations",
}

FRAGMENT_KEYWORDS = {
    "initial", "value", "values", "partial", "linear", "critical", "problem", "differential", "equation",
    "constant", "coefficient", "solution", "solve", "system", "application", "ordinary", "boundary",
    "higher", "order", "double", "triple", "iterated", "first", "second", "point", "points", "rate",
    "model", "general", "integer", "center", "radius", "diameter", "transformation", "non-homogeneous",
}

SPELLING = {"differantial": "differential"}

MAX_PROBLEM_CHARS = 4000
MAX_PHRASE_WORDS = 4


def split_keywords(raw):
    out = []
    for k in raw or []:
        for part in re.split(r"\s*'\s+|\s+'\s*|'\s*'|'\s*,\s*'|,|^'|'$", str(k)):
            if not part:
                continue
            part = re.sub(r"\s+", " ", part.strip().strip("'\"").strip()).lower()
            part = " ".join(SPELLING.get(w, w) for w in part.split(" "))
            if part:
                out.append(part)
    return out


def rejoin_phrases(words, phrases):
    out, i = [], 0
    while i < len(words):
        for n in range(min(MAX_PHRASE_WORDS, len(words) - i), 1, -1):
            chunk = words[i:i + n]
            if all(" " not in w for w in chunk) and " ".join(chunk) in phrases:
                out.append(" ".join(chunk))
                i += n
                break
        else:
            out.append(words[i])
            i += 1
    return out


def build_singular_map(vocab):
    mapping = {}
    for w in vocab:
        if w.endswith("ies") and w[:-3] + "y" in vocab:
            mapping[w] = w[:-3] + "y"
        elif w.endswith("s") and not w.endswith("ss") and w[:-1] in vocab:
            mapping[w] = w[:-1]
    return mapping


def normalise_text(s):
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def text_hash(s):
    return hashlib.sha256(re.sub(r"\s+", " ", s).strip().encode("utf-8")).hexdigest()[:16]


def exclusion_reasons(problem, answers, types, options):
    reasons = []
    n_blanks = problem.count("[ANS]")
    if n_blanks == 0:
        reasons.append("no_answer_blank")
    if not answers:
        reasons.append("no_answers")
    if n_blanks != len(answers):
        reasons.append("blank_count_mismatch")
    if not (len(answers) == len(types) == len(options)):
        reasons.append("answer_field_length_mismatch")
    if any(str(a).strip() == "" for a in answers):
        reasons.append("empty_answer")
    for name, rx in SCRAPE_ARTIFACTS.items():
        if re.search(rx, problem, re.I):
            reasons.append(f"scrape_artifact:{name}")
    if any(re.search(rx, str(a), re.I) for a in answers for rx in SCRAPE_ARTIFACTS.values()):
        reasons.append("scrape_artifact_in_answer")
    if re.search(NEEDS_VISUAL, problem, re.I):
        reasons.append("needs_missing_figure")
    if len(problem) > MAX_PROBLEM_CHARS:
        reasons.append("problem_too_long")
    for a, t, o in zip(answers, types, options):
        if t in ("MCS", "MCM") and not o:
            reasons.append("choice_without_options")
            break
    return reasons


def warnings_for(problem, answers, types):
    w = []
    if re.search(PROSE_REQUEST, problem, re.I):
        w.append("asks_for_prose")
    if len(set(types)) > 1:
        w.append("mixed_answer_types")
    if len(answers) > 6:
        w.append("many_blanks")
    return w


def load_items(src_dir):
    items = []
    for path in sorted(glob.glob(os.path.join(src_dir, "*.json"))):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for it in data:
            it["_source_file"] = os.path.basename(path)
            items.append(it)
    return items


def clean(src_dir):
    items = load_items(src_dir)
    vocab = {k for it in items for k in split_keywords(it.get("keywords"))}
    singular = build_singular_map(vocab)
    phrases = {singular.get(k, k) for k in vocab if " " in k} | {k for k in vocab if " " in k}

    kept, excluded = [], []
    seen = {}
    for it in items:
        kws = []
        words = [singular.get(k, k) for k in split_keywords(it.get("keywords"))]
        for k in rejoin_phrases(words, phrases):
            k = singular.get(k, k)
            if k not in kws:
                kws.append(k)
        specific = [k for k in kws if k not in GENERIC_KEYWORDS and k not in FRAGMENT_KEYWORDS]
        level = str(it.get("level", "")).strip()
        for v in VARIANTS:
            problem = normalise_text(str(it.get(f"problem_{v}", "")))
            answers = [str(a).strip() for a in it.get(f"answer_{v}", [])]
            types = list(it.get(f"answer_type_{v}", []))
            options = list(it.get(f"options_{v}", []))
            rec = {
                "uid": f"{it['id']}_{v}",
                "id": it["id"],
                "variant": v,
                "source_file": it["_source_file"],
                "subject": it.get("subject"),
                "topic": (it.get("topic") or "").strip(),
                "subtopic": (it.get("subtopic") or "").strip(),
                "level": int(level) if level.isdigit() else None,
                "keywords": kws,
                "keywords_specific": specific,
                "problem": problem,
                "n_blanks": problem.count("[ANS]"),
                "answers": answers,
                "answer_types": types,
                "options": options,
            }
            reasons = exclusion_reasons(problem, answers, types, options)
            h = text_hash(problem)
            if h in seen and not reasons:
                reasons.append(f"duplicate_of:{seen[h]}")
            if reasons:
                rec["exclusion_reasons"] = reasons
                excluded.append(rec)
                continue
            seen[h] = rec["uid"]
            rec["warnings"] = warnings_for(problem, answers, types)
            kept.append(rec)
    return items, kept, excluded


def report(items, kept, excluded):
    reason_counts = collections.Counter()
    for r in excluded:
        for x in r["exclusion_reasons"]:
            reason_counts[x.split(":")[0] if x.startswith("duplicate_of") else x] += 1
    by_subject = collections.defaultdict(lambda: {"kept": 0, "excluded": 0})
    for r in kept:
        by_subject[r["subject"]]["kept"] += 1
    for r in excluded:
        by_subject[r["subject"]]["excluded"] += 1
    kept_ids = {r["id"] for r in kept}
    return {
        "source_problems": len(items),
        "source_variants": len(items) * len(VARIANTS),
        "kept_variants": len(kept),
        "excluded_variants": len(excluded),
        "problems_with_at_least_one_kept_variant": len(kept_ids),
        "exclusion_reasons": dict(reason_counts.most_common()),
        "by_subject": dict(by_subject),
        "kept_answer_types": dict(collections.Counter(t for r in kept for t in r["answer_types"]).most_common()),
        "kept_blanks_per_variant": dict(sorted(collections.Counter(min(r["n_blanks"], 7) for r in kept).items())),
        "kept_level": dict(sorted(collections.Counter(str(r["level"]) for r in kept).items())),
        "kept_warnings": dict(collections.Counter(w for r in kept for w in r["warnings"]).most_common()),
        "kept_without_specific_keywords": sum(1 for r in kept if not r["keywords_specific"]),
    }


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="test_data")
    ap.add_argument("--out", default="test_data_clean")
    args = ap.parse_args(argv)
    items, kept, excluded = clean(args.src)
    os.makedirs(args.out, exist_ok=True)
    write_jsonl(os.path.join(args.out, "problems.jsonl"), kept)
    write_jsonl(os.path.join(args.out, "excluded.jsonl"), excluded)
    rep = report(items, kept, excluded)
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
