import argparse
import collections
import csv
import json
import math
import os
import sys

import nbformat
import numpy as np

from evaluation import judge, run_batch
from evaluation.grade_tolerant import SAGECELL_DOWN

CRITERIA = list(judge.CRITERIA)
DEFAULT_PROBLEMS = os.path.join("test_data", "test_data_sample", "problems.jsonl")
CRASH_PREFIX = "the notebook did not run to the end"


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _scores(run_dir, tag):
    rec = _load_json(os.path.join(run_dir, f"judge_{tag}.json"))
    if not rec or rec.get("error"):
        return None
    return {c: rec["scores"][c]["score"] for c in CRITERIA}


def _seen_uids(path):
    if not os.path.isdir(path):
        return set()
    dirs = {d for d in os.listdir(path) if os.path.isdir(os.path.join(path, d))}
    return dirs | {r["uid"] for r in read_jsonl(os.path.join(path, "grades_tolerant.jsonl"))}


def _gaps(path, uid, run, grades, judges):
    if not run:
        return ["no result.json"]
    if run.get("error"):
        return ["run error"]
    if SAGECELL_DOWN in (run.get("answers_error") or ""):
        return ["SageCell down"]
    gaps = [] if uid in grades else ["not graded"]
    return gaps + [f"judge {t} missing or failed" for t in judges if not _scores(os.path.join(path, uid), t)]


def load_condition(path, judges, problems):
    grades = {r["uid"]: r for r in read_jsonl(os.path.join(path, "grades_tolerant.jsonl"))}
    runs = {uid: run_batch.load_result(path, uid) for uid in problems}
    gaps = collections.defaultdict(list)
    for uid, run in runs.items():
        for reason in _gaps(path, uid, run, grades, judges):
            gaps[reason].append(uid)
    if gaps:
        raise SystemExit(f"incomplete condition {path}, rerun before stats: "
                         + "; ".join(f"{reason}: {', '.join(uids)}" for reason, uids in gaps.items()))
    lessons = {}
    for uid, run in runs.items():
        grade = grades[uid]
        scores = {t: _scores(os.path.join(path, uid), t) for t in judges}
        crashed = run.get("answers") is None and (run.get("answers_error") or "").startswith(CRASH_PREFIX)
        lessons[uid] = {"run": run, "grade": grade, "label": "correct" if grade["all_correct"] else "wrong",
                        "crashed": crashed, "scores": scores,
                        "notebook": os.path.join(path, uid, "notebook.ipynb"),
                        "subject": run.get("subject") or grade.get("subject") or problems[uid].get("subject"),
                        "mean": {c: float(np.mean([s[c] for s in scores.values()])) for c in CRITERIA}
                        if judges else None}
        if judges:
            lessons[uid]["mean"]["overall"] = float(np.mean(list(lessons[uid]["mean"].values())))
    return lessons


def _rate(k, n):
    return k / n if n else math.nan


def correctness(conditions, reference):
    rows = []
    for name, lessons in conditions.items():
        values = list(lessons.values())
        if not values:
            continue
        k = sum(x["label"] == "correct" for x in values)
        blanks = sum(x["grade"]["n_blanks"] for x in values)
        unparsed = sum(b["verdict"] == "unparsed" for x in values for b in x["grade"]["blanks"])
        rows.append([name, len(values), k, _rate(k, len(values)),
                     _rate(sum(x["grade"]["n_correct"] for x in values), blanks), unparsed,
                     sum(x["crashed"] for x in values)])
    header = ["condition", "n", "correct", "accuracy", "blank_accuracy", "unparsed_blanks", "notebook_crashed"]

    paired = []
    ref = conditions[reference]
    for name, lessons in conditions.items():
        common = [u for u in ref if u in lessons]
        if name == reference or not common:
            continue
        pairs = [(ref[u]["label"] == "correct", lessons[u]["label"] == "correct") for u in common]
        paired.append([f"{reference} vs {name}", len(common), pairs.count((True, True)), pairs.count((True, False)),
                       pairs.count((False, True)), pairs.count((False, False))])
    return ((header, rows),
            (["comparison", "n", "both_correct", "ref_only", "other_only", "both_wrong"], paired))


def judge_tables(conditions, reference, judges):
    columns = CRITERIA + ["overall"]
    means, by_judge = [], []
    for name, lessons in conditions.items():
        scored = [x for x in lessons.values() if x["mean"]]
        if not scored:
            continue
        means.append([name, len(scored)] + [float(np.mean([x["mean"][c] for x in scored])) for c in columns])
        by_judge.append([name] + [float(np.mean([np.mean(list(x["scores"][t].values())) for x in scored]))
                                  for t in judges] + [means[-1][-1]])

    agreement = []
    pooled = [x for lessons in conditions.values() for x in lessons.values() if x["mean"]]
    if len(judges) > 1:
        for c in columns:
            spreads = [np.ptp([x["scores"][t][c] if c != "overall" else np.mean(list(x["scores"][t].values()))
                               for t in judges]) for x in pooled]
            agreement.append([c, len(pooled), len(judges), _rate(sum(s <= 1 + 1e-9 for s in spreads), len(spreads))])
    return ((["condition", "n"] + columns, means),
            (["condition"] + list(judges) + ["all"], by_judge),
            (["criterion", "lessons", "judges", "within_1"], agreement))


def _quartiles(values):
    if not values:
        return [math.nan] * 3
    return [float(v) for v in np.percentile(values, [50, 25, 75])]


def _structure_ok(path):
    if not os.path.exists(path):
        return False
    from main import check_structure
    nb = nbformat.read(path, as_version=4)
    ran = not any(o.get("output_type") == "error" for c in nb.cells for o in c.get("outputs", []))
    return not check_structure(nb, outputs_embedded=ran)


def efficiency_table(conditions):
    measures = {"tokens": lambda r: (r.get("usage") or {}).get("total_tokens"),
                "llm_calls": lambda r: (r.get("usage") or {}).get("successful_requests"),
                # duration_s, not timings["total"]: only the pipeline writes timings
                "wall_s": lambda r: r.get("duration_s"),
                "tech_iterations": lambda r: r.get("technical_iterations"),
                "ped_iterations": lambda r: r.get("pedagogical_iterations")}
    rows = []
    for name, lessons in conditions.items():
        runs = [x["run"] for x in lessons.values() if x["run"]]
        if not runs:
            continue
        row = [name, len(runs)]
        for get in measures.values():
            row += _quartiles([v for r in runs if (v := get(r)) is not None])
        rejected = sum("rejected" in (r.get("technical_status"), r.get("pedagogical_status")) for r in runs)
        correct = sum(x["label"] == "correct" for x in lessons.values())
        total = sum(measures["tokens"](r) or 0 for r in runs)
        # baseline notebooks carry no cell roles, so the checker would fail every one of them
        checked = [x["notebook"] for x in lessons.values()
                   if x["run"] and not str(x["run"].get("system", "")).startswith("baseline")]
        passed = sum(map(_structure_ok, checked))
        rows.append(row + [_rate(rejected, len(runs)), _rate(total, correct), _rate(passed, len(checked))])
    header = ["condition", "runs"] + [f"{m}_{s}" for m in measures for s in ("median", "q1", "q3")]
    return header + ["rejected_rate", "tokens_per_correct", "structure_pass_rate"], rows


def verifier_tables(conditions):
    labels = ("correct", "wrong")
    confusion = []
    for name, lessons in conditions.items():
        pairs = [(x["run"].get("math_verdict") or "none", x["label"]) for x in lessons.values()]
        counts = collections.Counter(pairs)
        confusion += [[name, v] + [counts[(v, g)] for g in labels] for v in sorted({v for v, _ in pairs})]
    return ["condition", "verifier", *labels], confusion


def subject_table(conditions):
    known = {u: x["subject"] for c in conditions.values() for u, x in c.items() if x["subject"]}
    cells = collections.defaultdict(dict)
    for name, lessons in conditions.items():
        groups = collections.defaultdict(list)
        for uid, x in lessons.items():
            groups[known.get(uid, "unknown")].append(x)
        for subject, values in groups.items():
            k = sum(x["label"] == "correct" for x in values)
            cells[subject][name] = f"{_format(_rate(k, len(values)))} ({len(values)})"
    names = [n for n in conditions if any(n in row for row in cells.values())]
    return ["subject"] + names, [[s] + [cells[s].get(n, "-") for n in names] for s in sorted(cells)]


def _format(value):
    if isinstance(value, float):
        return "-" if math.isnan(value) else f"{value:.3f}"
    return str(value)


def write_section(out_dir, lines, title, tables, note=None):
    lines += [f"## {title}", ""]
    if not any(rows for _, (_, rows) in tables):
        lines += ["not available", ""]
        return
    if note:
        lines += [note, ""]
    for name, (header, rows) in tables:
        if not rows:
            lines += [f"{name}: not available", ""]
            continue
        cells = [[_format(v) for v in row] for row in rows]
        with open(os.path.join(out_dir, f"{name}.csv"), "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh, lineterminator="\n").writerows([header] + cells)
        lines += ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
        lines += ["| " + " | ".join(c.replace("|", "\\|") for c in row) + " |" for row in cells] + [""]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--conditions", required=True, help="NAME=dir pairs, comma-separated")
    ap.add_argument("--judges", default="", help="judge tags, comma-separated")
    ap.add_argument("--problems", help=f"problems.jsonl that defines the uids; default: {DEFAULT_PROBLEMS}, "
                                       "else every uid seen in any condition")
    ap.add_argument("--reference", help="default: P, else the first condition")
    ap.add_argument("--out", default=os.path.join("out", "batch", "stats"))
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    dirs = dict(item.split("=", 1) for item in args.conditions.split(","))
    judges = [t for t in args.judges.split(",") if t]
    reference = args.reference or ("P" if "P" in dirs else next(iter(dirs)))
    if reference not in dirs:
        raise SystemExit(f"--reference {reference} is not one of: {', '.join(dirs)}")
    source = args.problems or (DEFAULT_PROBLEMS if os.path.exists(DEFAULT_PROBLEMS) else None)
    if source:
        problems = {p["uid"]: p for p in run_batch.load_problems(source)}
    else:
        problems = {u: {} for u in sorted(set().union(*map(_seen_uids, dirs.values())))}
    conditions = {name: load_condition(path, judges, problems) for name, path in dirs.items()}
    os.makedirs(args.out, exist_ok=True)

    lines = ["# Results", "", f"Reference condition: {reference}", ""]
    lines += [f"- {n}: {p}" + ("" if os.path.isdir(p) else " (directory not found)") for n, p in dirs.items()] + [""]
    section = lambda *a, **k: write_section(args.out, lines, *a, **k)

    accuracy, paired = correctness(conditions, reference)
    section("Correctness", [("correctness", accuracy), ("paired", paired)],
            note="Descriptive numbers from one run per problem, no significance tests. Correct means every blank "
                 "passed the SageCell grader; blank_accuracy is the share of blanks that passed.")
    means, by_judge, agreement = judge_tables(conditions, reference, judges)
    section("Judge scores", [("judge_means", means), ("judge_by_judge", by_judge), ("judge_agreement", agreement)],
            note="Criterion scores are averaged over judges, then over lessons; overall is the mean of the criteria. "
                 "judge_by_judge shows whether the ranking holds for each judge; within_1 is the share of lessons "
                 "where the judges' scores differ by at most 1.")
    section("Efficiency and process", [("efficiency", efficiency_table(conditions))],
            note="structure_pass_rate reruns main.check_structure on each notebook; '-' for baseline "
                 "conditions, whose notebooks carry no cell roles.")
    section("Verifier confusion", [("verifier_confusion", verifier_tables(conditions))],
            note="Verifier verdict against the SageCell grade; a verifier pass is 'verified'.")
    section("Accuracy by subject", [("accuracy_by_subject", subject_table(conditions))])
    lines += ["## Figures", "", "Skipped: matplotlib is not in requirements.txt.", ""]

    path = os.path.join(args.out, "results.md")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    print(f"written: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
