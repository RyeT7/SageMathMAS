"""LLM answer judge: is each answer blank mathematically equivalent to the answer key?

Every blank of every lesson is judged on its own, from the problem text, the key and the given answer only (never
the notebook or the condition). Final rule, applied in make_numbers.py: a blank is correct when the SageMath grader
accepts it or a majority of the judges call it equivalent.
usage (from SageMathMAS/): python -m evaluation.answer_judge --grades out/test150/P/grades_isolated.jsonl \
    --run out/test150/P --tag grok --profile GROK --workers 8      (or --tag sonnet --claude-model sonnet)
"""
import argparse
import contextvars
import json
import os
import re
import subprocess
import tempfile
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from evaluation import judge
from evaluation.retry import with_backoff

SYSTEM = "You are a careful mathematics grader. You reply with a single JSON object and nothing else."


def answer_prompt(question, blank, expected, got):
    return (
        "A student answered one blank of the problem below. The blanks are marked [ANS] and numbered from 1 in "
        "order of appearance.\n\n"
        f"Problem:\n{question}\n\n"
        f"Blank: {blank}\nAnswer key for this blank: {expected}\nStudent answer for this blank: {got}\n\n"
        "Decide whether the student answer is mathematically correct for this blank, that is, equivalent to the "
        "answer key in any form or notation. A different value, a missing part, or an answer to a different "
        "question is not correct.\n"
        'Reply as JSON: {"equivalent": true or false, "reason": "one sentence"}')


def parse_verdict(raw):
    m = re.search(r"\{.*\}", raw or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        # a LaTeX backslash in the reason breaks JSON; the verdict flag itself is still readable
        flag = re.search(r'"equivalent"\s*:\s*(true|false)', m.group(0))
        data = {"equivalent": flag.group(1) == "true", "reason": "(reason not valid JSON)"} if flag else None
    if not isinstance(data, dict) or not isinstance(data.get("equivalent"), bool):
        raise ValueError(f"no equivalent flag in reply: {(raw or '')[:120]!r}")
    return data["equivalent"], str(data.get("reason", ""))


def majority(flags, need=2):
    return sum(bool(f) for f in flags) >= need


class ClaudeCLI:
    """Judge through `claude -p` (headless Claude Code): no tools, no hooks, no saved session."""

    def __init__(self, model):
        self.model = model

    def ask(self, prompt):
        cmd = ["claude", "-p", "--model", self.model, "--tools", "", "--system-prompt", SYSTEM,
               "--settings", '{"disableAllHooks": true}', "--no-session-persistence", "--output-format", "json"]
        # run outside the project so no project CLAUDE.md or memory reaches the judge
        done = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=600,
                              cwd=tempfile.gettempdir())
        if done.returncode:
            raise RuntimeError(f"claude -p exit {done.returncode}: {(done.stderr or done.stdout)[-300:]}")
        data = json.loads(done.stdout)
        if data.get("is_error"):
            raise RuntimeError(f"claude -p error: {str(data.get('result'))[:300]}")
        return data.get("result") or ""


def _reply(client, model, prompt):
    if isinstance(client, ClaudeCLI):
        return client.ask(prompt)
    response = with_backoff(lambda: judge._complete(client, model, [
        {"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]))
    return response.choices[0].message.content or ""


def judge_blank(client, model, item, attempts=2):
    row = dict(item, judge_model=model, equivalent=None, reason="", error=None)
    if item["got"] is None:
        row.update(equivalent=False, reason="no answer")
        return row
    prompt = answer_prompt(item["question"], item["blank"], item["expected"], item["got"])
    for attempt in range(attempts):
        try:
            row["equivalent"], row["reason"] = parse_verdict(_reply(client, model, prompt))
            row["error"] = None
            return row
        except Exception as e:
            row["error"] = f"{type(e).__name__}: {e}"
    return row


def items(grades_path, run_dir):
    with open(grades_path, encoding="utf-8") as fh:
        rows = [json.loads(l) for l in fh if l.strip()]
    for r in rows:
        with open(os.path.join(run_dir, r["uid"], "result.json"), encoding="utf-8") as fh:
            question = json.load(fh).get("question") or ""
        for b in r["blanks"]:
            yield {"uid": r["uid"], "blank": b["blank"], "question": question, "expected": b["expected"],
                   "got": b["got"]}


def main(argv=None):
    return contextvars.copy_context().run(_main, argv)


def _main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--grades", required=True)
    ap.add_argument("--run", required=True, help="condition folder holding <uid>/result.json")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--profile", help="OpenAI-compatible judge profile (JUDGE_<PROFILE>_*)")
    ap.add_argument("--claude-model", help="judge through `claude -p --model <this>` instead of a profile")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int)
    args = ap.parse_args(argv)
    if bool(args.profile) == bool(args.claude_model):
        ap.error("give exactly one of --profile and --claude-model")
    sys.stdout.reconfigure(encoding="utf-8")
    if args.claude_model:
        model, client = f"claude:{args.claude_model}", ClaudeCLI(args.claude_model)
    else:
        judge._PROFILE.set(args.profile)
        from dotenv import load_dotenv
        load_dotenv()
        if judge.self_judge_error():
            ap.error(judge.self_judge_error())
        model, client = judge.judge_model()[0], judge._client()
    out = os.path.join(args.run, f"answer_judge_{args.tag}.jsonl")
    done = {}
    if os.path.exists(out):
        with open(out, encoding="utf-8") as fh:
            done = {(r["uid"], r["blank"]): r for r in map(json.loads, filter(str.strip, fh))}
    todo = [it for it in items(args.grades, args.run)
            if (it["uid"], it["blank"]) not in done or done[(it["uid"], it["blank"])]["error"]]
    todo = todo[:args.limit] if args.limit else todo
    print(f"judge model: {model}; {len(todo)} blanks to judge -> {out}", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(contextvars.copy_context().run, judge_blank, client, model, it) for it in todo]
        for i, f in enumerate(as_completed(futures), 1):
            row = f.result()
            done[(row["uid"], row["blank"])] = row
            if i % 50 == 0 or i == len(todo):
                print(f"[{i}/{len(todo)}]", flush=True)
                with open(out, "w", encoding="utf-8", newline="\n") as fh:
                    for r in done.values():
                        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    errors = [r for r in done.values() if r["error"]]
    print(f"done: {len(done)} blanks, {len(errors)} errors" + (f", e.g. {errors[0]['error'][:200]}" if errors else ""))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
