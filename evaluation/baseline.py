import json
import os
import re
from typing import Any, Dict, List, Optional

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

import main_v4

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


def baseline_prompt(question: str, profile: Dict[str, str], n_blanks: int,
                    answer_format: Optional[str] = None) -> str:
    lines = [
        "Write a step-by-step SageMath tutorial that solves the problem below for a student.",
        f"Student profile: education level {profile['education']}, style {profile['style']}, "
        f"language {profile['language']}, detail level {profile['detail_level']}.",
        "Write the tutorial in Markdown. Put every piece of SageMath code in a ```sage fenced block. Each block "
        "becomes a code cell of a Jupyter notebook with a SageMath kernel, run top to bottom, and the text "
        "between blocks becomes Markdown cells. Start with the lesson purpose; the problem statement is inserted "
        "right after it automatically, so do not repeat it.",
        "",
        main_v4.LESSON_STANDARDS,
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
    return OpenAI()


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


def run_baseline(question: str, profile: Optional[Dict[str, str]] = None, notebook_path: Optional[str] = None,
                 n_blanks: Optional[int] = None, claim: Optional[dict] = None) -> Dict[str, Any]:
    profile = {**{k: v for k, v in main_v4.USER_PROFILE.items() if k != "question"}, **(profile or {})}
    notebook_path = notebook_path or "baseline_tutorial.ipynb"
    if n_blanks is None:
        n_blanks = question.count("[ANS]")
    model = main_v4.OPENAI_MODEL.removeprefix("openai/")
    prompt = baseline_prompt(question, profile, n_blanks, (claim or {}).get("answer_format"))
    response = _client().chat.completions.create(model=model, messages=[
        {"role": "system", "content": "You are a mathematics tutor who writes SageMath tutorials."},
        {"role": "user", "content": prompt},
    ])
    reply = response.choices[0].message.content or ""
    print(reply)

    nb = new_notebook()
    nb.metadata["kernelspec"] = {"name": "sagemath", "display_name": "SageMath", "language": "sage"}
    nb.cells = markdown_to_cells(reply)
    main_v4.enforce_problem_statement(nb, question)
    os.makedirs(os.path.dirname(os.path.abspath(notebook_path)), exist_ok=True)
    nbformat.write(nb, notebook_path)

    embedded = main_v4.embed_notebook_outputs(notebook_path)
    answers = main_v4.capture_answers(notebook_path) if n_blanks else {"answers": None, "error": None}
    if claim:
        verdict = main_v4.verify(claim, main_v4.notebook_code(notebook_path), runner=main_v4.select_runner())
        math_verdict, p_correct = verdict.status, verdict.p_correct
    else:
        math_verdict, p_correct = "unverifiable", None
    status = baseline_status(answers.get("error"), n_blanks, math_verdict)
    result = {
        "technical_status": status,
        "formal_claim": claim,
        "math_verdict": math_verdict,
        "math_p_correct": p_correct,
        "system": "baseline",
        "model": model,
        "question": question,
        "notebook_path": notebook_path,
        "n_blanks": n_blanks,
        "answers": answers.get("answers"),
        "answers_error": answers.get("error"),
        "n_cells": len(nb.cells),
        "n_code_cells": sum(1 for c in nb.cells if c.cell_type == "code"),
        "outputs_embedded": str(embedded),
        "usage": _usage(response),
    }
    print(f"\nbaseline: {status}, verifier {math_verdict}, answers {result['answers']}, "
          f"error {result['answers_error']}")
    return result
