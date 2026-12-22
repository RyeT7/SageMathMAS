"""Re-run every crashed (no_answer) notebook of P, B, A with each code cell isolated: a cell that raises is skipped
and execution continues. Then capture ANSWERS and grade with the same strict + tolerant grader.
usage (from SageMathMAS/): python -m evaluation.rerun_crashed out/test150/crash_rerun
Results feed evaluation/adjudication_test150.json (crash_rerun lists) and make_numbers.py."""
import json, os, shutil, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.getcwd())
from sagecell_client import run_sagecell
from evaluation import grade_tolerant

ROOT = sys.argv[1]
MARK = "__SKIP_ANSWERS__"
ERR = "__SKIP_CELLERR__"


def script(cells):
    parts = []
    for i, src in enumerate(cells):
        parts.append(f"try:\n    exec(preparse({src!r}))\nexcept Exception as _e:\n"
                     f"    print('{ERR}', {i}, type(_e).__name__, str(_e)[:150])\n")
    parts.append(f"try:\n    _w = [str(a) for a in ANSWERS]\nexcept NameError:\n    _w = 'undefined'\nprint('{MARK}' + repr(_w))\n")
    return "\n".join(parts)


def rerun(job):
    cond, uid, dst = job
    nb = json.load(open(os.path.join(dst, uid, "notebook.ipynb"), encoding="utf-8"))
    cells = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    for attempt in range(2):
        try:
            out, err = run_sagecell(script(cells), timeout=420)
            break
        except Exception as e:
            out, err = "", f"sagecell failure: {e}"
    errs = [l for l in out.splitlines() if l.startswith(ERR)]
    line = next((l for l in out.splitlines() if l.startswith(MARK)), None)
    answers = eval(line[len(MARK):]) if line else None
    r = json.load(open(os.path.join(dst, uid, "result.json"), encoding="utf-8"))
    r.update(answers=answers if isinstance(answers, list) else None, answers_error=None if line else (err or "no output")[-300:])
    json.dump(r, open(os.path.join(dst, uid, "result.json"), "w", encoding="utf-8"))
    return cond, uid, len(cells), errs, answers, None if line else (err or "no output")[-200:]


jobs = []
for cond in "PBA":
    dst = os.path.join(ROOT, cond)
    shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst)
    for l in open(f"out/test150/{cond}/grades_tolerant.jsonl", encoding="utf-8"):
        g = json.loads(l)
        if not g["all_correct"] and any(b["verdict"] == "no_answer" for b in g["blanks"]):
            shutil.copytree(f"out/test150/{cond}/{g['uid']}", os.path.join(dst, g["uid"]))
            jobs.append((cond, g["uid"], dst))
print(f"{len(jobs)} crashed notebooks", flush=True)
log = []
with ThreadPoolExecutor(4) as ex:
    for cond, uid, n, errs, answers, fail in ex.map(rerun, jobs):
        log.append({"cond": cond, "uid": uid, "cells": n, "cell_errors": errs, "answers": answers, "fail": fail})
        print(cond, uid, f"skipped {len(errs)}/{n}", "FAIL " + fail if fail else "", flush=True)
json.dump(log, open(os.path.join(ROOT, "rerun_log.json"), "w", encoding="utf-8"), indent=1)
summary = {}
for cond in "PBA":
    dst = os.path.join(ROOT, cond)
    runs = grade_tolerant.load_runs(dst)
    rows = grade_tolerant.regrade(grade_tolerant.grade(runs, adjudications={}), runs, label=dst)
    grade_tolerant.write_grades(rows, os.path.join(dst, "grades_tolerant.jsonl"))
    summary[cond] = {"crashed": len(rows), "recovered_correct": sum(r["all_correct"] for r in rows),
                     "correct_uids": [r["uid"] for r in rows if r["all_correct"]]}
json.dump(summary, open(os.path.join(ROOT, "summary.json"), "w", encoding="utf-8"), indent=1)
print(json.dumps({c: {k: v for k, v in s.items() if k != "correct_uids"} for c, s in summary.items()}))
