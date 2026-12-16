import argparse
import collections
import contextvars
import json
import os
import statistics
import sys
import types
from concurrent.futures import ThreadPoolExecutor, as_completed

import nbformat

from evaluation import run_batch
from evaluation.retry import is_transient, with_backoff

CRITERIA = {
    "purpose": (
        "The lesson states its purpose before the problem: learning objectives the student can check off and why "
        "the skill matters.",
        "1 = no purpose or objectives; 3 = a vague goal, or objectives only after the problem; 5 = clear, "
        "student-facing objectives and motivation before the problem."),
    "intuition": (
        "An everyday analogy or story builds intuition for the key idea, mapped explicitly to the math and "
        "mathematically faithful.",
        "1 = no analogy; 3 = an analogy that is generic, loosely connected, or never mapped to the math; "
        "5 = a vivid, relatable analogy mapped part by part to the math, with its limits stated."),
    "explanation": (
        "Each step explains what is done and why (the rule or reason), not only what the code does.",
        "1 = steps are code with little explanation; 3 = explains what but rarely why; 5 = every step explains "
        "what and why and links to the underlying rule."),
    "level_fit": (
        "Language, tone, depth and pace suit a university student: easy to understand, in English.",
        "1 = clearly too hard, too simple or not in English; 3 = partly suitable; 5 = easy to understand and "
        "suitable throughout."),
    "visualization": (
        "Figures or simulations make the key idea visible and are introduced and interpreted in the text.",
        "1 = no figure; 3 = a figure that is barely relevant or not explained; 5 = relevant figure(s) or a "
        "simulation that clarifies the idea, with what to look for and what it shows."),
    "math_presentation": (
        "All mathematics is typeset in LaTeX, both in the text and in the computed outputs, with labels; no plain-text "
        "math (x^2, sqrt(2), 3/4, <=), Unicode math symbols or raw printed dumps.",
        "1 = mostly plain-text math or raw printed dumps; 3 = mixed; 5 = LaTeX throughout, clean and labelled."),
    "summary": (
        "The lesson ends with a summary of what was learned, not only the final answer.",
        "1 = no conclusion, or only the answer; 3 = the answer plus a brief recap; 5 = the answer to every part, "
        "a recap of the ideas matching the objectives, and a common mistake to watch out for."),
    "consistency": (
        "The prose agrees with the computed outputs: no contradictions, wrong numbers or wrong claims in the text.",
        "1 = major contradictions or errors; 3 = minor slips; 5 = fully consistent."),
}

SYSTEM = ("You are an experienced mathematics teacher and instructional designer who grades tutorial notebooks "
          "for students. You grade strictly and consistently against the rubric, and you never reward length.")


_PROFILE = contextvars.ContextVar("judge_profile", default=None)


def judge_env(name):
    # JUDGE_PROFILE=GROK reads JUDGE_GROK_MODEL / _BASE_URL / _API_KEY, so one .env holds all judges.
    # --profile sets a per-thread value so judges can run in parallel threads without sharing os.environ
    profile = (_PROFILE.get() or os.environ.get("JUDGE_PROFILE") or "").strip().upper()
    return (os.environ.get(f"JUDGE_{profile}_{name}" if profile else f"JUDGE_{name}") or "").strip()


def judge_model():
    model = judge_env("MODEL")
    generator = (os.environ.get("OPENAI_MODEL") or "").strip()
    model = (model or generator).removeprefix("openai/")
    return model, model == generator.removeprefix("openai/")


def self_judge_error():
    if judge_env("MODEL") and not judge_model()[1]:
        return None
    return ("JUDGE_MODEL is unset or equals OPENAI_MODEL, so the judge would grade its own model's work. "
            "Set JUDGE_MODEL to another model or pass --allow-self-judge.")


def tagged(name, tag):
    stem, ext = os.path.splitext(name)
    return f"{stem}_{tag}{ext}" if tag else name


def render_notebook(path, output_limit=800, with_images=False):
    nb = nbformat.read(path, as_version=4)
    parts, images = [], []
    for i, c in enumerate(nb.cells):
        # no mas_role in the header: only the pipeline's notebooks carry it, which would reveal the system
        parts.append(f"--- cell {i} | {c.cell_type} ---")
        parts.append(c.source.strip())
        if c.cell_type == "code":
            outs = []
            for o in c.get("outputs", []):
                if o.get("output_type") == "stream":
                    outs.append(("printed text", o.get("text", "").strip()))
                elif o.get("output_type") == "error":
                    outs.append(("error", f"{o.get('ename', '')}: {o.get('evalue', '')}"))
                else:
                    d = o.get("data") or {}
                    if "image/png" in d:
                        images.append(d["image/png"])
                        outs.append(("figure", f"[figure {len(images)}, attached as an image]" if with_images
                                     else "[a rendered figure]"))
                    elif "text/markdown" in d:
                        outs.append(("rendered markdown", d["text/markdown"].strip()))
                    elif "text/latex" in d:
                        outs.append(("rendered math", d["text/latex"].strip()))
                    else:
                        outs.append(("printed text", str(d.get("text/plain", "")).strip()))
            if outs:
                text = "\n".join(f"[{kind}] {value}" for kind, value in outs if value)
                parts.append("Output:\n" + (text[:output_limit] + " ..." if len(text) > output_limit else text))
            else:
                parts.append("Output: (none)")
    text = "\n".join(parts)
    return (text, images) if with_images else text


def user_content(prompt, images, max_images):
    if not images or max_images <= 0:
        return prompt
    content = [{"type": "text", "text": prompt}]
    for n, png in enumerate(images[:max_images], 1):
        content.append({"type": "text", "text": f"Figure {n}:"})
        content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png}"}})
    if len(images) > max_images:
        content.append({"type": "text", "text": f"({len(images) - max_images} more figure(s) not attached.)"})
    return content


def judge_prompt(problem, notebook_text):
    from main_v4 import AUDIENCE
    rubric = "\n".join(f"- {name}: {what}\n  Scale: {scale}" for name, (what, scale) in CRITERIA.items())
    fields = ",\n".join(f'    "{name}": {{"score": <1-5>, "reason": "<one or two sentences>"}}' for name in CRITERIA)
    return f"""Grade this tutorial notebook as a lesson for the student below.

Student: {AUDIENCE}.

Problem the lesson teaches:
{problem}

Rubric (integer scores 1-5; use 2 and 4 for in-between quality):
{rubric}

Notes:
- Outputs marked [rendered math] or [rendered markdown] are displayed as typeset math; [printed text] is raw text.
- A [figure] is an image the student sees. When figures are attached as images, judge what they actually show
  (readability, labels, legends, whether they make the idea visible); otherwise judge them from the code that
  draws them and the text around them.
- Do not judge whether the final answer is correct; that is graded separately. Do judge whether the prose
  contradicts the computed outputs.

Return ONLY valid JSON:
{{
  "scores": {{
{fields}
  }},
  "strengths": "<one sentence>",
  "weaknesses": "<one sentence>"
}}

Notebook:
{notebook_text}
"""


def parse_scores(raw):
    from main_v4 import _parse_json
    data = _parse_json(raw)
    scores = data.get("scores") if isinstance(data, dict) else None
    if not isinstance(scores, dict):
        raise ValueError("no scores object")
    out = {}
    for name in CRITERIA:
        item = scores.get(name)
        score = item.get("score") if isinstance(item, dict) else item
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not 1 <= score <= 5:
            raise ValueError(f"missing or invalid score for {name}")
        out[name] = {"score": int(round(score)), "reason": str(item.get("reason", "")) if isinstance(item, dict) else ""}
    return out, {k: str(data.get(k, "")) for k in ("strengths", "weaknesses")}


def _client():
    from openai import OpenAI
    base_url = judge_env("BASE_URL") or None
    api_key = judge_env("API_KEY") or None
    return OpenAI(base_url=base_url, api_key=api_key, timeout=float(judge_env("TIMEOUT") or 180))


def _complete(client, model, messages):
    extra = {"extra_body": json.loads(judge_env("EXTRA_BODY"))} if judge_env("EXTRA_BODY") else {}
    if not judge_env("STREAM"):
        return client.chat.completions.create(model=model, messages=messages, **extra)
    # a slow reasoning model sends nothing for minutes when not streaming, which trips the client timeout
    stream = client.chat.completions.create(model=model, messages=messages, stream=True, **extra)
    text = "".join(c.choices[0].delta.content or "" for c in stream if c.choices)
    message = types.SimpleNamespace(content=text)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)], usage=None)


def judge_one(run, run_dir, client=None, attempts=2, max_images=6):
    notebook = os.path.join(run_dir, "notebook.ipynb")
    model, same = judge_model()
    record = {"uid": run["uid"], "system": run.get("system", "pipeline"), "subject": run.get("subject"),
              "judge_model": model, "judge_is_generator_model": same, "error": None, "error_transient": None}
    if not os.path.exists(notebook):
        record.update(error="no notebook", error_transient=False)
        return record
    rendered = render_notebook(notebook, with_images=max_images > 0)
    text, images = rendered if max_images > 0 else (rendered, [])
    prompt = judge_prompt(run.get("problem") or run.get("question", ""), text)
    record["figures"] = len(images)
    record["figures_attached"] = min(len(images), max(max_images, 0))
    client = client or _client()
    last = transient = None
    for _ in range(attempts):
        try:
            response = with_backoff(lambda: _complete(client, model, [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": user_content(prompt, images, max_images)}]))
            scores, notes = parse_scores(response.choices[0].message.content or "")
            record.update(scores=scores, mean=round(statistics.mean(s["score"] for s in scores.values()), 3),
                          **notes)
            u = getattr(response, "usage", None)
            record["usage"] = {"prompt_tokens": getattr(u, "prompt_tokens", 0),
                               "completion_tokens": getattr(u, "completion_tokens", 0)}
            return record
        except Exception as e:
            last, transient = f"{type(e).__name__}: {e}", is_transient(e)
    record.update(error=last, error_transient=transient)
    return record


def _needs_judging(path):
    if not os.path.exists(path):
        return True
    with open(path, encoding="utf-8") as fh:
        return bool(json.load(fh).get("error"))


def load_judgements(out_dir, tag=None):
    rows = []
    for uid in sorted(os.listdir(out_dir)) if os.path.isdir(out_dir) else []:
        path = os.path.join(out_dir, uid, tagged("judge.json", tag))
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                rows.append(json.load(fh))
    return rows


def means(rows):
    ok = [r for r in rows if not r.get("error")]
    if not ok:
        return {}
    out = {name: round(statistics.mean(r["scores"][name]["score"] for r in ok), 2) for name in CRITERIA}
    out["overall"] = round(statistics.mean(r["mean"] for r in ok), 2)
    return out


def report(rows, against=None):
    ok = [r for r in rows if not r.get("error")]
    lines = [f"judged: {len(ok)} of {len(rows)} (errors: {len(rows) - len(ok)})"]
    if ok and ok[0].get("judge_is_generator_model"):
        lines.append("warning: the judge is the generator model (self-preference bias)")
    if against is not None:
        common = {r["uid"] for r in ok} & {r["uid"] for r in against if not r.get("error")}
        a = means([r for r in ok if r["uid"] in common])
        b = means([r for r in against if r["uid"] in common and not r.get("error")])
        lines += ["", f"Mean scores on the {len(common)} problems judged in both runs",
                  f"{'criterion':20s} {'this run':>9s} {'other run':>10s} {'diff':>6s}"]
        for name in list(CRITERIA) + ["overall"]:
            if name in a and name in b:
                lines.append(f"{name:20s} {a[name]:9.2f} {b[name]:10.2f} {a[name] - b[name]:+6.2f}")
    else:
        m = means(ok)
        lines += ["", "Mean scores (1-5)"] + [f"  {k:20s} {v:.2f}" for k, v in m.items()]
    by_subject = collections.defaultdict(list)
    for r in ok:
        by_subject[r.get("subject")].append(r["mean"])
    lines += ["", "Overall mean by subject"]
    lines += [f"  {str(k):30s} {statistics.mean(v):.2f} ({len(v)})" for k, v in sorted(by_subject.items(), key=str)]
    weakest = sorted(ok, key=lambda r: r["mean"])[:10]
    lines += ["", "Lowest-scored lessons"]
    lines += [f"  {r['uid']} {r['mean']:.2f}: {r.get('weaknesses', '')[:140]}" for r in weakest]
    return "\n".join(lines)


def main(argv=None, client=None):
    # run in a copied context so --profile ends with this call; otherwise later in-process callers inherit it
    return contextvars.copy_context().run(_main, argv, client)


def _main(argv=None, client=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=run_batch.DEFAULT_OUT["pipeline"])
    ap.add_argument("--against", help="another batch folder to compare with, e.g. the baseline run")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--uids", help="comma-separated uids")
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--max-images", type=int, default=6,
                    help="figures sent to the judge as images per notebook; 0 sends none")
    ap.add_argument("--tag", help="write judge_<tag>.json so several judges can score the same runs")
    ap.add_argument("--allow-self-judge", action="store_true")
    ap.add_argument("--workers", type=int, default=1, help="notebooks judged in parallel by this process")
    ap.add_argument("--profile", help="judge profile for this call only (default: JUDGE_PROFILE)")
    args = ap.parse_args(argv)
    if args.profile:
        _PROFILE.set(args.profile)
    sys.stdout.reconfigure(encoding="utf-8")
    from dotenv import load_dotenv
    load_dotenv()

    model, same = judge_model()
    if not args.report_only and not args.allow_self_judge and self_judge_error():
        ap.error(self_judge_error())
    print(f"judge model: {model}" + (" (same as the generator model)" if same else ""))
    failed = []
    if not args.report_only:
        wanted = set(args.uids.split(",")) if args.uids else None
        runs = [r for r in (run_batch.load_result(args.out, uid) for uid in sorted(os.listdir(args.out))
                            if os.path.isdir(os.path.join(args.out, uid))) if r]
        runs = [r for r in runs if not wanted or r["uid"] in wanted]
        # error rows are retried so a dropped connection or exhausted quota does not need --redo
        todo = [r for r in runs if args.redo or _needs_judging(os.path.join(args.out, r["uid"], tagged("judge.json", args.tag)))]
        todo = todo[:args.limit] if args.limit else todo
        print(f"{len(runs)} runs, {len(todo)} to judge")
        def judge_task(run):
            return run, judge_one(run, os.path.join(args.out, run["uid"]), client, max_images=args.max_images)

        # pool threads start with an empty context, so each task runs in a copy that carries --profile
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = [pool.submit(contextvars.copy_context().run, judge_task, run) for run in todo]
            # saved as each finishes, so a stop keeps every judgement already returned
            for i, future in enumerate(as_completed(futures), 1):
                run, rec = future.result()
                run_dir = os.path.join(args.out, run["uid"])
                with open(os.path.join(run_dir, tagged("judge.json", args.tag)), "w", encoding="utf-8",
                          newline="\n") as fh:
                    json.dump(rec, fh, ensure_ascii=False, indent=2)
                print(f"[{i}/{len(todo)}] {run['uid']}: "
                      + (f"ERROR {rec['error']}" if rec["error"] else f"{rec['mean']:.2f}"))
                if rec["error"]:
                    failed.append(rec)

    rows = load_judgements(args.out, args.tag)
    against = load_judgements(args.against, args.tag) if args.against else None
    text = report(rows, against)
    report_path = os.path.join(args.out, tagged("judge_report.txt", args.tag))
    with open(report_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")
    print("\n" + text)
    print(f"\nwritten: {report_path}")
    return run_batch.exit_code(failed)


if __name__ == "__main__":
    raise SystemExit(main())
