import argparse
import json
import os
import sys

from evaluation import judge, run_batch
from evaluation.retry import with_backoff


def pairwise_prompt(problem, first, second):
    from main_v4 import AUDIENCE
    criteria = "\n".join(f"- {name}: {what}" for name, (what, _) in judge.CRITERIA.items())
    return f"""Decide which of two tutorial notebooks better teaches the problem to the student below.

Student: {AUDIENCE}.

Problem both lessons teach:
{problem}

Consider these criteria:
{criteria}

Do not reward length, and do not favour a lesson because of its position. Answer "tie" only if neither is better.

Return ONLY valid JSON:
{{"winner": "1" | "2" | "tie", "reason": "<one or two sentences>"}}

=== Lesson 1 ===
{first}

=== Lesson 2 ===
{second}
"""


def parse_winner(raw):
    from main_v4 import _parse_json
    data = _parse_json(raw)
    winner = str(data.get("winner", "")).strip().lower() if isinstance(data, dict) else ""
    if winner not in ("1", "2", "tie"):
        raise ValueError("missing or invalid winner")
    return winner, str(data.get("reason", ""))


def ask(client, model, prompt, usage, attempts=2):
    for attempt in range(attempts):
        try:
            response = with_backoff(lambda: client.chat.completions.create(model=model, messages=[
                {"role": "system", "content": judge.SYSTEM},
                {"role": "user", "content": prompt}]))
            u = getattr(response, "usage", None)
            for key in usage:
                usage[key] += getattr(u, key, 0)
            return parse_winner(response.choices[0].message.content or "")
        except Exception:
            if attempt == attempts - 1:
                raise


def compare_one(uid, a_dir, b_dir, client):
    runs = [run_batch.load_result(d, uid) or {} for d in (a_dir, b_dir)]
    model = judge.judge_model()[0]
    row = {"uid": uid, "a_dir": a_dir, "b_dir": b_dir,
           "a_system": runs[0].get("system", "pipeline"), "b_system": runs[1].get("system", "pipeline"),
           "judge_model": model, "order_ab": None, "order_ba": None, "final": None, "consistent": False,
           "reason_ab": "", "reason_ba": "", "usage": {"prompt_tokens": 0, "completion_tokens": 0}, "error": None}
    problem = next((r.get("problem") or r.get("question") for r in runs if r.get("problem") or r.get("question")), None)
    if not problem:
        row["error"] = "no problem text in result.json"
        return row
    a, b = (judge.render_notebook(os.path.join(d, uid, "notebook.ipynb")) for d in (a_dir, b_dir))
    try:
        for order, first, second, labels in (("ab", a, b, {"1": "A", "2": "B"}), ("ba", b, a, {"1": "B", "2": "A"})):
            winner, reason = ask(client, model, pairwise_prompt(problem, first, second), row["usage"])
            row[f"order_{order}"], row[f"reason_{order}"] = labels.get(winner, "tie"), reason
    except Exception as e:
        row["error"] = f"{type(e).__name__}: {e}"
        return row
    row["consistent"] = row["order_ab"] == row["order_ba"]
    row["final"] = row["order_ab"] if row["consistent"] else "tie"
    return row


def report(rows):
    ok = [r for r in rows if not r.get("error")]
    wins = {label: sum(r["final"] == label for r in ok) for label in ("A", "B", "tie")}
    lines = [f"compared: {len(ok)} of {len(rows)} (errors: {len(rows) - len(ok)})",
             f"wins A: {wins['A']}, wins B: {wins['B']}, ties: {wins['tie']}"]
    if ok:
        lines.append(f"consistency rate: {sum(r['consistent'] for r in ok) / len(ok):.2f}")
    return "\n".join(lines)


def main(argv=None, client=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="batch folder A")
    ap.add_argument("--b", required=True, help="batch folder B")
    ap.add_argument("--tag", required=True, help="judge tag used in the output file name")
    ap.add_argument("--out", required=True, help="results folder")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--uids", help="comma-separated uids")
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--allow-self-judge", action="store_true")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    from dotenv import load_dotenv
    load_dotenv()
    if not args.allow_self_judge and judge.self_judge_error():
        ap.error(judge.self_judge_error())

    path = os.path.join(args.out, f"pairwise_{args.tag}.jsonl")
    rows = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            rows = {r["uid"]: r for r in map(json.loads, filter(str.strip, fh))}
    wanted = set(args.uids.split(",")) if args.uids else None
    uids = [uid for uid in sorted(os.listdir(args.a))
            if all(os.path.exists(os.path.join(d, uid, "notebook.ipynb")) for d in (args.a, args.b))
            and (not wanted or uid in wanted)]
    # error rows are retried so that an exhausted free-tier quota does not require --redo
    todo = [uid for uid in uids if args.redo or uid not in rows or rows[uid]["error"]]
    todo = todo[:args.limit] if args.limit else todo
    if any((r["a_dir"], r["b_dir"]) != (args.a, args.b) for uid, r in rows.items() if uid not in todo):
        ap.error(f"{path} holds rows for other --a/--b folders; use another --tag or --out")

    print(f"judge model: {judge.judge_model()[0]}\n{len(uids)} shared runs, {len(todo)} to compare")
    os.makedirs(args.out, exist_ok=True)
    client = client or (judge._client() if todo else None)
    for i, uid in enumerate(todo, 1):
        row = rows[uid] = compare_one(uid, args.a, args.b, client)
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
            fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values())
        os.replace(path + ".tmp", path)
        print(f"[{i}/{len(todo)}] {uid}: " + (f"ERROR {row['error']}" if row["error"] else row["final"]))

    print("\n" + report(list(rows.values())))
    print(f"\nwritten: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
