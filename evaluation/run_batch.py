import argparse
import collections
import contextlib
import datetime
import json
import os
import re
import sys
import time
import traceback

import sagecell_client
from evaluation import retry

DEFAULT_OUT = {
    "pipeline": os.path.join("out", "batch", "sample100"),
    "baseline": os.path.join("out", "batch", "baseline100"),
    "ablation": os.path.join("out", "batch", "ablation100"),
    "repair": os.path.join("out", "batch", "SD"),
}
PROBLEM_FIELDS = ("uid", "id", "variant", "subject", "topic", "subtopic", "level", "keywords",
                  "keywords_specific", "n_blanks", "answers", "answer_types", "options", "warnings")


class _Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            st.write(s)
        return len(s)

    def flush(self):
        for st in self.streams:
            st.flush()

    def isatty(self):
        return False


def load_problems(path, uids=None, limit=None):
    with open(path, encoding="utf-8") as fh:
        problems = [json.loads(line) for line in fh if line.strip()]
    if uids:
        wanted = set(uids)
        problems = [p for p in problems if p["uid"] in wanted or p["id"] in wanted]
    return problems[:limit] if limit else problems


def result_path(out_dir, uid):
    return os.path.join(out_dir, uid, "result.json")


def load_result(out_dir, uid):
    path = result_path(out_dir, uid)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def is_done(out_dir, uid, retry_errors=False, retry_crashed=False):
    rec = load_result(out_dir, uid)
    return rec is not None and not (retry_errors and rec.get("error")) \
        and not (retry_crashed and rec.get("answers_error"))


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def problem_text(problem):
    """The problem as a student sees it: WeBWorK dropdown choices missing from the extracted text are appended."""
    text = problem["problem"]
    shown = _norm(text)
    lines = [f"Choices for blank ({i + 1}): " + " | ".join(opts)
             for i, (kind, opts) in enumerate(zip(problem.get("answer_types") or [], problem.get("options") or []))
             if kind in ("MCS", "MCM") and opts and not all(_norm(o) in shown for o in opts)]
    return text + ("\n" + "\n".join(lines) if lines else "")


def run_one(problem, out_dir, pipeline, system="pipeline", extra=None):
    run_dir = os.path.join(out_dir, problem["uid"])
    os.makedirs(run_dir, exist_ok=True)
    notebook = os.path.join(run_dir, "notebook.ipynb")
    previous = load_result(out_dir, problem["uid"]) or {}
    attempt = (previous.get("attempt") or 0) + 1
    attempts = list(previous.get("attempts") or [])
    if previous:
        attempts.append({k: previous.get(k) for k in ("attempt", "started_at", "error", "error_transient")})
    if os.path.exists(notebook):  # run_pipeline would treat it as the previous notebook and revise it
        os.remove(notebook)
    started = datetime.datetime.now().isoformat(timespec="seconds")
    t0 = time.time()
    error, transient, result = None, None, {}
    outages_before = sagecell_client.outages
    with open(os.path.join(run_dir, "log.txt"), "w", encoding="utf-8") as log:
        tee = _Tee(sys.stdout, log)
        with contextlib.redirect_stdout(tee):
            try:
                result = pipeline(question=problem_text(problem), notebook_path=notebook,
                                  n_blanks=problem.get("n_blanks"), **(extra or {})) or {}
            except Exception as exc:
                error, transient = traceback.format_exc(), retry.is_transient(exc)
                print(error)
    if not error and sagecell_client.outages > outages_before:
        error = (f"SageCell outage during the run ({sagecell_client.outages - outages_before} failed kernel calls); "
                 "result discarded")
        transient = True
    record = {k: problem.get(k) for k in PROBLEM_FIELDS}
    record["expected_answers"] = record.pop("answers")
    record.update(system=system, started_at=started, duration_s=round(time.time() - t0, 1), error=error,
                  error_transient=transient, attempt=attempt)
    if attempts:
        record["attempts"] = attempts
    record.update(result)
    record["system"] = system
    with open(result_path(out_dir, problem["uid"]), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2, default=str)
    return record


def write_summary(out_dir, problems):
    rows = [r for r in (load_result(out_dir, p["uid"]) for p in problems) if r is not None]
    tmp = os.path.join(out_dir, f"summary.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps({k: r.get(k) for k in (
                "uid", "system", "subject", "topic", "level", "n_blanks", "error", "technical_status", "pedagogical_status",
                "math_verdict", "stated_answer_check", "answers", "expected_answers", "answers_error",
                "technical_iterations", "pedagogical_iterations", "usage", "duration_s")}, ensure_ascii=False,
                default=str) + "\n")
    for attempt in range(5):  # another shard may be reading the file for a moment
        try:
            os.replace(tmp, os.path.join(out_dir, "summary.jsonl"))
            break
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.5)
    return rows


def claim_ready(claims_dir, uid):
    rec = load_result(claims_dir, uid)
    return bool(rec and not rec.get("error"))


def in_claim_order(todo, claims_dir, skipped, poll=20):
    """Yield problems whose pipeline claim exists, waiting for the rest; the pipeline writes <claims_dir>/.done
    when it will produce no more results, and whatever still has no claim then goes to `skipped`."""
    pending = list(todo)
    while pending:
        ready = next((p for p in pending if claim_ready(claims_dir, p["uid"])), None)
        if ready:
            pending.remove(ready)
            yield ready
        elif os.path.exists(os.path.join(claims_dir, ".done")):
            break
        else:
            time.sleep(poll)
    skipped.extend(pending)


def totals(rows):
    usage = collections.Counter()
    for r in rows:
        usage.update({k: v for k, v in (r.get("usage") or {}).items() if isinstance(v, int)})
    return {
        "runs": len(rows),
        "errors": sum(1 for r in rows if r.get("error")),
        "answers_captured": sum(1 for r in rows if r.get("answers") is not None),
        "technical_status": dict(collections.Counter(r.get("technical_status") for r in rows if not r.get("error"))),
        "pedagogical_status": dict(collections.Counter(r.get("pedagogical_status") for r in rows if not r.get("error"))),
        "math_verdict": dict(collections.Counter(r.get("math_verdict") for r in rows if not r.get("error"))),
        "usage": dict(usage),
    }


def exit_code(rows):
    """0 = every result is error-free, 1 = only transient errors remain (rerun), 2 = a non-transient error."""
    errors = [r for r in rows if r.get("error")]
    return 2 if any(not r.get("error_transient") for r in errors) else int(bool(errors))


def main(argv=None, pipeline=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--problems", default=os.path.join("test_data", "test_data_sample", "problems.jsonl"))
    ap.add_argument("--system", choices=sorted(DEFAULT_OUT), default="pipeline")
    ap.add_argument("--out")
    ap.add_argument("--tag", help="separate output folder and system name, e.g. for another model")
    ap.add_argument("--claims-from", default=DEFAULT_OUT["pipeline"],
                    help="pipeline output folder whose sealed claims the baseline is verified against")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--uids", help="comma-separated uids or problem ids")
    ap.add_argument("--retry-errors", action="store_true")
    ap.add_argument("--retry-crashed", action="store_true",
                    help="also rerun, from scratch, problems whose notebook did not run to the end (answers_error)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--shard", help="I/N: run only problems whose position mod N is I, so N processes share one folder")
    ap.add_argument("--wait-claims", action="store_true",
                    help="baseline and repair only: wait for each problem's pipeline claim in --claims-from instead of requiring it up front")
    args = ap.parse_args(argv)
    suffix = f"_{args.tag}" if args.tag else ""
    args.out = args.out or DEFAULT_OUT[args.system] + suffix

    problems = load_problems(args.problems, args.uids.split(",") if args.uids else None, args.limit)
    mine = problems
    if args.shard:
        index, count = map(int, args.shard.split("/"))
        mine = problems[index::count]
    todo = [p for p in mine if not is_done(args.out, p["uid"], args.retry_errors, args.retry_crashed)]
    print(f"{len(mine)} problems selected, {len(mine) - len(todo)} already done, {len(todo)} to run")
    print(f"output: {args.out}")
    if args.dry_run:
        for p in todo:
            print(f"  {p['uid']}  ({p['subject']} | {p['topic']}, {p['n_blanks']} blank(s))")
        return 0

    uses_claims = args.system in ("baseline", "repair")
    if uses_claims:
        from evaluation.baseline import load_claim
    if pipeline is None and args.system == "baseline":
        from evaluation.baseline import run_baseline as pipeline
    elif pipeline is None and args.system == "repair":
        from evaluation.baseline import run_repair as pipeline
    elif pipeline is None:
        from main_v4 import run_pipeline as pipeline
    os.makedirs(args.out, exist_ok=True)
    skipped = []
    queue = in_claim_order(todo, args.claims_from, skipped) if uses_claims and args.wait_claims else todo
    for i, p in enumerate(queue, 1):
        print(f"\n{'#' * 70}\n# [{i}/{len(todo)}] {p['uid']}  ({p['subject']} | {p['topic']})\n{'#' * 70}")
        if uses_claims:
            extra = {"claim": load_claim(args.claims_from, p["uid"])}
        else:
            extra = {"max_tech": 1, "max_ped": 0} if args.system == "ablation" else None
        rec = run_one(p, args.out, pipeline, args.system + suffix, extra)
        if rec["error"]:
            status = "ERROR"
        elif uses_claims:
            status = f"{rec.get('technical_status')} (verifier {rec.get('math_verdict')})"
        else:
            status = f"{rec.get('technical_status')} / {rec.get('pedagogical_status')}"
        print(f"# [{i}/{len(todo)}] {p['uid']} -> {status} in {rec['duration_s']}s")
        write_summary(args.out, problems)

    rows = write_summary(args.out, problems)
    print("\n" + json.dumps(totals(rows), ensure_ascii=False, indent=2))
    if skipped:
        print(f"no pipeline claim for {len(skipped)} problem(s): " + ", ".join(p["uid"] for p in skipped))
        return 2
    return exit_code([r for r in rows if r["uid"] in {p["uid"] for p in mine}])


if __name__ == "__main__":
    sys.exit(main())
