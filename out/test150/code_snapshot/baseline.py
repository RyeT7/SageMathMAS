import collections
import json
import os
import re
import threading
import types
from typing import Any, Dict, List, Optional

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

import main_v4
from attempt_budget import MAX_REPAIRS
from evaluation.retry import with_backoff

CODE_LANGS = ("", "sage", "sagemath", "python", "py", "python3")
FENCE = re.compile(r"^```[ \t]*([\w+-]*)[^\n]*\n(.*?)^```[ \t]*$", re.DOTALL | re.MULTILINE)


def load_claim(claims_dir: Optional[str], uid: str) -> Optional[dict]:
    if not claims_dir:
        return None
    path = os.path.join(claims_dir, uid, "result.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh).get("formal_claim") or None


def baseline_status(answers_error: Optional[str], n_blanks: int, math_verdict: str) -> str:
    if n_blanks and answers_error:
        return "rejected"
    return "rejected" if math_verdict in main_v4.MATH_FAILURES else "accepted"


def baseline_prompt(question: str, n_blanks: int, answer_format: Optional[str] = None) -> str:
    lines = [
        "Write a step-by-step SageMath tutorial that solves the problem below for a student.",
        f"Student: {main_v4.AUDIENCE}.",
        "Write the tutorial in Markdown. Put every piece of SageMath code in a ```sage fenced block. Each block "
        "becomes a code cell of a Jupyter notebook with a SageMath kernel, run top to bottom, and the text "
        "between blocks becomes Markdown cells. Start with the lesson purpose; the problem statement is inserted "
        "right after it automatically, so do not repeat it.",
        "",
        main_v4.LESSON_STANDARDS,
        main_v4.SAGEMATH_RULES,
        "A setup cell runs first and already imports display, Markdown and Math from IPython.display. "
        "Display computed results as rendered math with show(...) or display(Math(latex(...))), never print(). "
        "Draw figures in 2D and call .show() on them; do not use plot3d.",
        "",
    ]
    if n_blanks:
        lines.append(
            f"The problem has {n_blanks} answer blank(s), marked [ANS] and numbered (1) to ({n_blanks}) in order. "
            f"The last code block must define ANSWERS = [...], a Python list with exactly {n_blanks} entries: "
            "the answer for each blank in order, as Sage objects or strings.")
    if answer_format:
        lines.append(f"The last code block must also define FINAL_ANSWER, which must be {answer_format}.")
    lines += ["", "Problem:", question.strip()]
    return "\n".join(lines)


def markdown_to_cells(text: str) -> List[Any]:
    cells, pos = [], 0
    for m in FENCE.finditer(text):
        if m.group(1).lower() not in CODE_LANGS:
            continue
        before = text[pos:m.start()].strip()
        if before:
            cells.append(new_markdown_cell(before))
        code = m.group(2).strip("\n")
        if code.strip():
            cells.append(new_code_cell(code))
        pos = m.end()
    rest = text[pos:].strip()
    if rest:
        cells.append(new_markdown_cell(rest))
    return cells


def _client():
    from openai import OpenAI
    # a stalled request otherwise waits the client default of 600 s before the retry that usually succeeds
    return OpenAI(timeout=float(os.environ.get("OPENAI_TIMEOUT", 600)))


def _usage(response) -> Dict[str, int]:
    u = getattr(response, "usage", None)
    prompt_details = getattr(u, "prompt_tokens_details", None)
    completion_details = getattr(u, "completion_tokens_details", None)
    return {
        "prompt_tokens": int(getattr(u, "prompt_tokens", 0) or 0),
        "cached_prompt_tokens": int(getattr(prompt_details, "cached_tokens", 0) or 0),
        "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0),
        "reasoning_tokens": int(getattr(completion_details, "reasoning_tokens", 0) or 0),
        "total_tokens": int(getattr(u, "total_tokens", 0) or 0),
        "successful_requests": 1,
    }


def _request(client, model, messages):
    if not os.environ.get("OPENAI_STREAM"):
        response = client.chat.completions.create(model=model, messages=messages)
        return response.choices[0].message.content or "", response
    # some gateways hold a long non-streamed reply until the client times out; a stream keeps the connection busy
    parts, usage = [], None
    for chunk in client.chat.completions.create(model=model, messages=messages, stream=True,
                                                stream_options={"include_usage": True}):
        if chunk.choices and chunk.choices[0].delta.content:
            parts.append(chunk.choices[0].delta.content)
        usage = chunk.usage or usage
    return "".join(parts), types.SimpleNamespace(usage=usage)


def _complete(client, model, messages):
    deadline = os.environ.get("OPENAI_DEADLINE")
    if not deadline:
        return _request(client, model, messages)
    # a stalled request can outlive the client timeout; past the deadline it is abandoned (daemon thread) and retried
    box = {}

    def run():
        try:
            box["value"] = _request(client, model, messages)
        except BaseException as exc:
            box["error"] = exc

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(float(deadline))
    if worker.is_alive():
        raise TimeoutError("completion passed OPENAI_DEADLINE")
    if "error" in box:
        raise box["error"]
    return box["value"]


def _attempt(client, model, messages, question, notebook_path, n_blanks, claim):
    """One model call, then build, write, verify, embed outputs and capture answers."""
    reply, response = with_backoff(lambda: _complete(client, model, messages))
    print(reply)

    nb = new_notebook()
    nb.metadata["kernelspec"] = {"name": "sagemath", "display_name": "SageMath", "language": "sage"}
    nb.cells = markdown_to_cells(reply)
    main_v4.enforce_structure(nb, question)
    nbformat.write(nb, notebook_path)
    verdict = (main_v4.verify(claim, main_v4.notebook_code(notebook_path), runner=main_v4.select_runner())
               if claim else None)
    embedded = main_v4.embed_notebook_outputs(notebook_path)
    answers = main_v4.capture_answers(notebook_path) if n_blanks else {"answers": None, "error": None}
    return {"reply": reply, "usage": _usage(response), "nb": nb, "verdict": verdict, "embedded": embedded,
            "answers": answers}


def _result(a, system, model, question, notebook_path, n_blanks, claim, usage):
    verdict, answers = a["verdict"], a["answers"]
    math_verdict, p_correct = (verdict.status, verdict.p_correct) if verdict else ("unverifiable", None)
    status = baseline_status(answers.get("error"), n_blanks, math_verdict)
    result = {
        "technical_status": status,
        "formal_claim": claim,
        "math_verdict": math_verdict,
        "math_p_correct": p_correct,
        "system": system,
        "model": model,
        "question": question,
        "notebook_path": notebook_path,
        "n_blanks": n_blanks,
        "answers": answers.get("answers"),
        "answers_error": answers.get("error"),
        "n_cells": len(a["nb"].cells),
        "n_code_cells": sum(1 for c in a["nb"].cells if c.cell_type == "code"),
        "outputs_embedded": str(a["embedded"]),
        "usage": usage,
    }
    print(f"\n{system}: {status}, verifier {math_verdict}, answers {result['answers']}, "
          f"error {result['answers_error']}")
    return result


def _start(question, notebook_path, n_blanks, claim):
    notebook_path = notebook_path or "baseline_tutorial.ipynb"
    if n_blanks is None:
        n_blanks = question.count("[ANS]")
    messages = [
        {"role": "system", "content": "You are a mathematics tutor who writes SageMath tutorials."},
        {"role": "user", "content": baseline_prompt(question, n_blanks, (claim or {}).get("answer_format"))},
    ]
    os.makedirs(os.path.dirname(os.path.abspath(notebook_path)), exist_ok=True)
    return notebook_path, n_blanks, messages


def run_baseline(question: str, notebook_path: Optional[str] = None, n_blanks: Optional[int] = None,
                 claim: Optional[dict] = None) -> Dict[str, Any]:
    notebook_path, n_blanks, messages = _start(question, notebook_path, n_blanks, claim)
    model = main_v4.OPENAI_MODEL.removeprefix("openai/")
    a = _attempt(_client(), model, messages, question, notebook_path, n_blanks, claim)
    return _result(a, "baseline", model, question, notebook_path, n_blanks, claim, a["usage"])


def _problems(a, notebook_path, n_blanks):
    """What a single agent with execution feedback would see: a crashed cell, missing answers, a failed check.
    Never includes the expected answers."""
    problems = []
    for i, cell in enumerate(nbformat.read(notebook_path, as_version=4).cells):
        err = next((o for o in cell.get("outputs", []) if o.get("output_type") == "error"), None) \
            if cell.cell_type == "code" else None
        if err:
            problems.append(f"Code cell {i} crashed with {err.get('ename')}: {err.get('evalue')}\n"
                            f"Cell source:\n{cell.source}")
            break
    if n_blanks and a["answers"].get("error"):
        problems.append(f"The notebook did not produce the ANSWERS list: {a['answers']['error']}")
    verdict = a["verdict"]
    if verdict and verdict.status in main_v4.MATH_FAILURES:
        problems.append(f"The check of the final answer failed ({verdict.status}). "
                        + (getattr(verdict, "revision_instruction", None) or ""))
    return [p.strip() for p in problems]


def run_repair(question: str, notebook_path: Optional[str] = None, n_blanks: Optional[int] = None,
               claim: Optional[dict] = None, max_repairs: int = MAX_REPAIRS, client=None) -> Dict[str, Any]:
    """Compute-matched baseline: one agent that sees execution feedback and rewrites the whole tutorial."""
    notebook_path, n_blanks, messages = _start(question, notebook_path, n_blanks, claim)
    model = main_v4.OPENAI_MODEL.removeprefix("openai/")
    client = client or _client()
    usage, history = collections.Counter(), []
    while True:
        a = _attempt(client, model, messages, question, notebook_path, n_blanks, claim)
        usage.update(a["usage"])
        problems = _problems(a, notebook_path, n_blanks)
        if not problems or len(history) >= min(max_repairs, MAX_REPAIRS):
            break
        history.append({"round": len(history) + 1, "problems": problems})
        messages += [
            {"role": "assistant", "content": a["reply"]},
            {"role": "user", "content": "Running your tutorial showed these problems:\n\n" + "\n\n".join(problems)
             + "\n\nWrite the complete corrected tutorial in the same Markdown format."},
        ]
    result = _result(a, "repair", model, question, notebook_path, n_blanks, claim, dict(usage))
    result.update(repair_rounds=len(history), repair_history=history)
    return result
