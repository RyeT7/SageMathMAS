import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from evaluation import retry, run_batch

# reasoning judges are slow and may hang without these; set only if .env does not already
JUDGE_EXTRA_BODY = {"KIMI": '{"reasoning_effort":"low"}',
                    "NEMOTRON": '{"chat_template_kwargs":{"enable_thinking":false}}'}
# per-judge overrides: STREAM/TIMEOUT for slow endpoints, WORKERS = notebooks judged in parallel
JUDGE_SLOW = {"MISTRAL": {"WORKERS": 8}}


def _batch_process(argv):
    """run_batch in its own process: it redirects stdout and counts SageCell outages in globals, so threads would mix runs."""
    out, shard = argv[argv.index("--out") + 1], argv[argv.index("--shard") + 1].replace("/", "of")
    logs = os.path.join(os.path.dirname(os.path.normpath(out)), "logs")
    os.makedirs(logs, exist_ok=True)
    with open(os.path.join(logs, f"{os.path.basename(os.path.normpath(out))}_{shard}.log"), "a", encoding="utf-8") as log:
        return subprocess.call([sys.executable, "-u", "-m", "evaluation.run_batch", *argv], stdout=log,
                               stderr=subprocess.STDOUT)


def _default_steps():
    from evaluation import grade_tolerant, judge, stats
    return {"run_batch": _batch_process, "grade_tolerant": grade_tolerant.main, "judge": judge.main,
            "stats": stats.main}


def _call(step, argv):
    """Return code of a step; a SystemExit counts as its code, a message as a non-transient failure."""
    try:
        return step(argv) or 0
    except SystemExit as exc:
        if exc.code is None or isinstance(exc.code, int):
            return exc.code or 0
        print(exc.code)
        return 2


def main(argv=None, steps=None, sleep=time.sleep):
    ap = argparse.ArgumentParser()
    ap.add_argument("--problems", default=os.path.join("test_data", "test_data_sample", "problems.jsonl"))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--uids", help="comma-separated uids or problem ids")
    ap.add_argument("--out-root", default=os.path.join("out", "batch"))
    ap.add_argument("--judges", default="grok,gemini,kimi,nemotron,mistral", help="judge names, comma-separated")
    ap.add_argument("--workers", type=int, default=4, help="parallel run_batch processes per condition (P, B and A run together)")
    ap.add_argument("--judge-workers", type=int, default=12, help="judge steps (condition x judge) run in parallel")
    ap.add_argument("--max-passes", type=int, default=3, help="passes per step while failures are non-transient")
    ap.add_argument("--max-wait", type=float, default=600, help="cap in seconds of the backoff after a transient failure")
    args = ap.parse_args(argv)
    from dotenv import load_dotenv
    load_dotenv()
    steps = steps or _default_steps()

    problems = run_batch.load_problems(args.problems, args.uids.split(",") if args.uids else None, args.limit)
    os.makedirs(args.out_root, exist_ok=True)
    subset = os.path.join(args.out_root, "problems.jsonl")
    with open(subset, "w", encoding="utf-8", newline="\n") as fh:
        fh.writelines(json.dumps(p, ensure_ascii=False) + "\n" for p in problems)
    print(f"{len(problems)} problems -> {subset}")

    dirs = {name: os.path.join(args.out_root, name) for name in "PBA"}
    tags = [j.strip().lower() for j in args.judges.split(",") if j.strip()]

    def run_step(label, name, step_argv, folder):
        passes, transient = 0, 0
        while True:
            print(f"[{label}] start pass {passes + transient + 1}")
            rc = _call(steps[name], step_argv)
            print(f"[{label}] rc={rc}")
            if rc == 0:
                return
            if rc == 1:
                wait = retry.wait_seconds(None, transient, cap=args.max_wait)
                transient += 1
                print(f"[{label}] transient failure, retry {transient} in {wait:.0f}s")
                sleep(wait)
                continue
            passes += 1
            if passes >= args.max_passes:
                raise SystemExit(f"step {label} still failing after {passes} passes; "
                                 f"inspect result.json / judge_<tag>.json errors in {folder}")
            print(f"[{label}] non-transient failure, pass {passes + 1} of {args.max_passes}")

    common = ["--problems", subset]
    shards = max(1, args.workers)
    done_marker = os.path.join(dirs["P"], ".done")
    os.makedirs(dirs["P"], exist_ok=True)
    if os.path.exists(done_marker):
        os.remove(done_marker)

    def batch_step(name, system, extra, i):
        # a shard that keeps failing must not stop the others; rerunning the command resumes
        try:
            run_step(f"run_batch {name} {i + 1}/{shards}", "run_batch",
                     common + ["--system", system, "--out", dirs[name], "--retry-errors",
                               "--shard", f"{i}/{shards}"] + extra, dirs[name])
        except SystemExit as exc:
            return str(exc.code)

    def mark_pipeline_done(futures):
        # baseline shards wait for pipeline claims until this marker says no more will arrive
        problems_failed = [f.result() for f in futures]
        with open(done_marker, "w") as fh:
            fh.write("done")
        return problems_failed

    batch_conditions = (("P", "pipeline", []), ("B", "baseline", ["--claims-from", dirs["P"], "--wait-claims"]),
                        ("A", "ablation", []))
    with ThreadPoolExecutor(max_workers=3 * shards + 1) as pool:
        futures = {name: [pool.submit(batch_step, name, system, extra, i) for i in range(shards)]
                   for name, system, extra in batch_conditions}
        pool.submit(mark_pipeline_done, futures["P"])
        failures = [f.result() for fs in futures.values() for f in fs if f.result()]
    if failures:
        raise SystemExit("\n".join(failures) + "\nRerun the same command to resume; finished work is skipped.")
    for name in "PBA":
        run_step(f"grade_tolerant {name}", "grade_tolerant", ["--out", dirs[name]], dirs[name])
    for tag in tags:
        if tag.upper() in JUDGE_EXTRA_BODY:
            os.environ.setdefault(f"JUDGE_{tag.upper()}_EXTRA_BODY", JUDGE_EXTRA_BODY[tag.upper()])

    for tag in tags:
        for key in ("STREAM", "TIMEOUT"):
            if key in JUDGE_SLOW.get(tag.upper(), {}):
                os.environ.setdefault(f"JUDGE_{tag.upper()}_{key}", JUDGE_SLOW[tag.upper()][key])

    def judge_step(name, tag):
        # a judge that keeps failing must not stop the others; finished notebooks are skipped on the next run
        try:
            run_step(f"judge {name} {tag}", "judge", ["--out", dirs[name], "--tag", tag, "--max-images", "0",
                                                      "--profile", tag.upper(), "--workers",
                                                      str(JUDGE_SLOW.get(tag.upper(), {}).get("WORKERS", 1))], dirs[name])
        except SystemExit as exc:
            return str(exc.code)

    with ThreadPoolExecutor(max_workers=max(1, args.judge_workers)) as pool:
        failures = [f for f in pool.map(lambda nt: judge_step(*nt), [(n, t) for n in "PBA" for t in tags]) if f]
    if failures:
        raise SystemExit("\n".join(failures) + "\nRerun the same command to resume; finished work is skipped.")
    run_step("stats", "stats", ["--conditions", ",".join(f"{n}={d}" for n, d in dirs.items()),
                                "--judges", ",".join(tags), "--problems", subset,
                                "--out", os.path.join(args.out_root, "stats")], args.out_root)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
