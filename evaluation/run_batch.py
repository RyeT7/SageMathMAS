import argparse
import collections
import contextlib
import datetime
import json
import os
import sys
import time
import traceback

DEFAULT_PROFILE = {
    "education": "Undergraduate",
    "style": "Clear and friendly",
    "language": "English",
    "detail_level": "Detailed",
}
DEFAULT_OUT = {
    "pipeline": os.path.join("out", "batch", "sample100"),
    "baseline": os.path.join("out", "batch", "baseline100"),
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


def is_done(out_dir, uid, retry_errors=False):
    rec = load_result(out_dir, uid)
    return rec is not None and not (retry_errors and rec.get("error"))


def run_one(problem, out_dir, profile, pipeline, system="pipeline", extra=None):
    run_dir = os.path.join(out_dir, problem["uid"])
    os.makedirs(run_dir, exist_ok=True)
    notebook = os.path.join(run_dir, "notebook.ipynb")
    started = datetime.datetime.now().isoformat(timespec="seconds")
    t0 = time.time()
    error, result = None, {}
    with open(os.path.join(run_dir, "log.txt"), "w", encoding="utf-8") as log:
        tee = _Tee(sys.stdout, log)
        with contextlib.redirect_stdout(tee):
            try:
                result = pipeline(question=problem["problem"], profile=profile, notebook_path=notebook,
                                  n_blanks=problem.get("n_blanks"), **(extra or {})) or {}
            except Exception:
                error = traceback.format_exc()
                print(error)
    record = {k: problem.get(k) for k in PROBLEM_FIELDS}
    record["expected_answers"] = record.pop("answers")
    record.update(system=system, profile=profile, started_at=started, duration_s=round(time.time() - t0, 1), error=error)
    record.update(result)
    with open(result_path(out_dir, problem["uid"]), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2, default=str)
    return record


def write_summary(out_dir, problems):
    rows = [r for r in (load_result(out_dir, p["uid"]) for p in problems) if r is not None]
    with open(os.path.join(out_dir, "summary.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps({k: r.get(k) for k in (
                "uid", "system", "subject", "topic", "level", "n_blanks", "error", "technical_status", "pedagogical_status",
                "math_verdict", "stated_answer_check", "answers", "expected_answers", "answers_error",
                "technical_iterations", "pedagogical_iterations", "usage", "duration_s")}, ensure_ascii=False,
                default=str) + "\n")
    return rows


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


def main(argv=None, pipeline=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--problems", default=os.path.join("test_data_sample", "problems.jsonl"))
    ap.add_argument("--system", choices=sorted(DEFAULT_OUT), default="pipeline")
    ap.add_argument("--out")
    ap.add_argument("--claims-from", default=DEFAULT_OUT["pipeline"],
                    help="pipeline output folder whose sealed claims the baseline is verified against")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--uids", help="comma-separated uids or problem ids")
    ap.add_argument("--retry-errors", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    for key, value in DEFAULT_PROFILE.items():
        ap.add_argument(f"--{key.replace('_', '-')}", default=value)
    args = ap.parse_args(argv)
    args.out = args.out or DEFAULT_OUT[args.system]

    profile = {k: getattr(args, k) for k in DEFAULT_PROFILE}
    problems = load_problems(args.problems, args.uids.split(",") if args.uids else None, args.limit)
    todo = [p for p in problems if not is_done(args.out, p["uid"], args.retry_errors)]
    print(f"{len(problems)} problems selected, {len(problems) - len(todo)} already done, {len(todo)} to run")
    print(f"output: {args.out}")
    if args.dry_run:
        for p in todo:
            print(f"  {p['uid']}  ({p['subject']} | {p['topic']}, {p['n_blanks']} blank(s))")
        return 0

    if args.system == "baseline":
        from evaluation.baseline import load_claim
    if pipeline is None and args.system == "baseline":
        from evaluation.baseline import run_baseline as pipeline
    elif pipeline is None:
        from main_v4 import run_pipeline as pipeline
    os.makedirs(args.out, exist_ok=True)
    for i, p in enumerate(todo, 1):
        print(f"\n{'#' * 70}\n# [{i}/{len(todo)}] {p['uid']}  ({p['subject']} | {p['topic']})\n{'#' * 70}")
        extra = {"claim": load_claim(args.claims_from, p["uid"])} if args.system == "baseline" else None
        rec = run_one(p, args.out, profile, pipeline, args.system, extra)
        if rec["error"]:
            status = "ERROR"
        elif args.system == "baseline":
            status = f"{rec.get('technical_status')} (verifier {rec.get('math_verdict')})"
        else:
            status = f"{rec.get('technical_status')} / {rec.get('pedagogical_status')}"
        print(f"# [{i}/{len(todo)}] {p['uid']} -> {status} in {rec['duration_s']}s")
        write_summary(args.out, problems)

    rows = write_summary(args.out, problems)
    print("\n" + json.dumps(totals(rows), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
