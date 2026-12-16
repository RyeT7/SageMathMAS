"""Grades under isolated cell execution: every code cell runs on its own and a cell that raises is skipped.

A notebook that ran to the end defines the same ANSWERS either way, so its existing tolerant grade is reused;
every notebook that did not define ANSWERS was re-executed cell by cell by evaluation/rerun_crashed.py and graded
there. The original run folders are not modified; the result is written to <cond>/grades_isolated.jsonl.
usage (from SageMathMAS/): python -m evaluation.grade_isolated out/test150 out/test150/crash_rerun P B A
"""
import json
import os
import sys


def no_answer(row):
    return not row["all_correct"] and any(b["verdict"] == "no_answer" for b in row["blanks"])


def merge(original, rerun):
    """original, rerun: uid -> grade row. Every no_answer lesson must have a rerun row, and only those."""
    missing = sorted(u for u, r in original.items() if no_answer(r) and u not in rerun)
    extra = sorted(u for u in rerun if u not in original or not no_answer(original[u]))
    assert not missing and not extra, (missing[:3], extra[:3])
    return [dict(rerun.get(u, r), isolated_rerun=u in rerun) for u, r in sorted(original.items())]


def read(path):
    with open(path, encoding="utf-8") as fh:
        return {r["uid"]: r for r in map(json.loads, filter(str.strip, fh))}


def main(argv=None):
    run, rerun_root, *conds = argv or sys.argv[1:]
    for c in conds:
        rows = merge(read(os.path.join(run, c, "grades_tolerant.jsonl")),
                     read(os.path.join(rerun_root, c, "grades_tolerant.jsonl")))
        path = os.path.join(run, c, "grades_isolated.jsonl")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"{c}: {sum(r['all_correct'] for r in rows)}/{len(rows)} correct, "
              f"{sum(r['isolated_rerun'] for r in rows)} from isolated re-execution -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
