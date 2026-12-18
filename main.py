import ast
import os
import re
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Optional, List, Dict, Any

from dotenv import load_dotenv
from attempt_budget import MAX_ATTEMPTS
from blank_schema import schema_prompt, validate_schema, validate_answers
from cell_repair import diagnose, apply_patches
from math_review import review_math
from specification_review import review_spec
from sagecell_client import run_sagecell, run_sagecell_rich, select_runner
from verifier import implemented_kinds, new_claim, notebook_code, verify
from crewai import Agent, Task, Crew
from crewai.tools import tool
import nbformat
from nbformat.v4 import new_notebook, new_markdown_cell, new_code_cell, new_output


load_dotenv()

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "").strip()
if not OPENAI_API_KEY or not OPENAI_MODEL:
    raise RuntimeError(
        "OPENAI_API_KEY and OPENAI_MODEL must be set."
    )

_OPENAI_LLM = OPENAI_MODEL if OPENAI_MODEL.startswith("openai/") else f"openai/{OPENAI_MODEL}"
LLM_FAST  = _OPENAI_LLM
LLM_SMART = _OPENAI_LLM

DEFAULT_QUESTION = "determine x from |(3-4x)/7| > 3+2x"
AUDIENCE = "a university student; explanations must be easy to understand; written in English"

SAGEMATH_RULES = r"""SAGEMATH RULES
• No solve(), desolve(), find_root() or solve_ineq(): show each step yourself. diff, integral, limit, sum,
  series and matrix methods are allowed; display the expression before and after.
• Declare symbols with var() first. Fractions: QQ(3)/4 or 3/4, never Rational(3, 4) (its 2nd argument is a base).
  Never pass a decimal to QQ: QQ('2.9') fails, write QQ(29)/10.
• A matrix acts on a column vector as A*v. v*A is a row vector times A (it equals A.transpose()*v), so the
  map x -> Ax is A*v.
• show_step(r"Label", v1, v2, ...) from the setup cell shows the label, then each value on its own line
  below it. Pass the lines of a derivation as separate values in order, matching the markdown. The label
  names the move only (e.g. r"Case 1: multiply by $7$, collect terms, divide by $18$"), never the result.
  Never print(). Write labels as double-quoted raw strings: a prime in r'$f'(x)$' ends the string.
• Compute every shown value with Sage from earlier values; never type a number or expression you worked
  out by hand (no bound = -1). Solve an equation or inequality linear in x with lines = isolate(rel, x) from
  the setup cell: it returns every line, with x on the left and the sign handled. Show them with
  show_step(r"Solve for $x$", *lines) and read the bound with lines[-1].rhs(); the solution set of the solved
  line is RealSet(lines[-1]).
• Otherwise transform an equation or inequality as an object: add or subtract terms with + and -, and
  multiply or divide only with scale(rel, c) from the setup cell, which reverses an inequality when c < 0
  (scale(-18*x > 18, -QQ(1)/18) gives x < -1).
• Never use * or / on an inequality: Sage never reverses its sign, so use scale(rel, c).
• These are methods, not functions: expr.trig_reduce(), expr.simplify_full(), expr.simplify_trig(),
  expr.collect(x), expr.coefficient(x, n), expr.partial_fraction(x), expr.roots(x).
• Substitute with expr.subs(t=value); never call an expression, expr(value). In an ODE declare
  v = function('v') and write v(t) and v(0).
• Series: expr.series(k == 0, n) or expr.taylor(k, 0, n), never expr.series(k, 0, n).
• Definite integral with a symbolic bound: simplify the integrand first, add assume(t > 0) if Sage asks.
  To show a formula without evaluating it, pass hold=True: integral(f, u, 0, t, hold=True).
• Never name a variable after a Sage function (point, plot, line, arrow, text, vector, sum, diff, limit).
• Code is Python: no math notation such as [0, oo) inside code.
• Sets of reals: build a set from a solved relation with RealSet(rel), e.g. RealSet(x < -1) is (-oo, -1); never
  pick RealSet.open, closed or unbounded_* by hand for it (direction and endpoints come from the relation).
  Combine with A.union(B) and A.intersection(B). The empty set is RealSet(); RealSet.empty() does not exist.
• Figures: 2D only (plot, parametric_plot, implicit_plot, region_plot, list_plot, plot_vector_field,
  point, line, arrow), label the axes, and call .show().
• axes_labels() returns None: call g.axes_labels([...]) on its own line, then g.show().
• Plot labels, legends and text() are drawn by matplotlib mathtext, not LaTeX: no \lvert or \rvert (write
  |v|), and font commands take braces (\mathbf{z}, \mathrm{d}, never \mathbf z).
• One idea per code cell, at most 8 lines (12 for a figure), no comments. Each cell ends with show_step(...)
  or .show().
• At most 3 show_step calls per cell and no loops that display results: show a small table with one
  show_step of a matrix or list, or pick one sample.
• show_step labels are raw LaTeX strings, never built with str() or +.
"""


LESSON_STANDARDS = r"""LESSON STANDARDS
• Purpose first: "# <lesson title>", "## What you will learn" (2-4 objectives, "You will be able to ...")
  and why the skill matters. No solving here.
• "## The big idea": the story explains only the ONE key idea the problem hinges on (e.g. absolute value =
  how far, ignoring direction). It never models every term of the problem: if a part does not fit, leave it
  out, do not force it. It is a concrete daily-life scene the student has seen (money, food, shopping,
  walking, phones, sports, queues), told in 2-4 plain short sentences with no math words inside the story.
  Give one mini example with real numbers, e.g. "the shop is 5 steps to your left or 5 to your right:
  5 steps either way". Then the mapping, 1-3 lines of "story thing = math thing" with the math in LaTeX,
  using the problem's own expressions, never placeholders such as A and B,
  and one line on what the story does not cover. It must be mathematically faithful.
• The "approach" cell has a small markdown table: Step | What we do (plain words) | In math (LaTeX). In the
  table write absolute values as \lvert x \rvert, since | splits columns. A step's markdown recalls the story
  in one short phrase only where the key idea is used (e.g. "Left or right of the shop?"); elsewhere it does
  not mention the story.
• 3-5 steps. A step is one meaningful move (e.g. "solve case 1"), not one algebra operation: routine moves
  (clear a denominator, collect terms, divide) stay inside the same step and the same code cell. Each step's
  markdown is at most 2 short sentences: what we do and why.
• The first figure shows the problem itself (e.g. both sides of an equation or inequality) with the answer
  point or region marked and labelled.
• All mathematics in LaTeX, $...$ inline or $$...$$ displayed, also in result labels. Never plain text
  (x^2, sqrt(2), <=), Unicode symbols (≤, π) or backticks.
• Every computed result is shown as rendered math with a short label, never as printed text.
• At least one figure; for a process (iteration, sum, ODE, sequence), a simulation that plots successive
  states. Say what to look for before the figure and what it shows after it.
• The last cell is "## Summary": the answer to every part, "### What you learned" (3-5 bullets matching
  the objectives) and "### Watch out for" (the most common mistake).
"""


INVALID_ESCAPE = re.compile(r'\\\\|\\u(?![0-9a-fA-F]{4})|\\(?!["\\/bfnrtu])')
LATEX_AFTER_ESCAPE = {
    "\f": ("f", "rac|orall|lat"),
    "\b": ("b", "egin|eta|ar|inom|ig|igl|igr|igcup|igcap|oldsymbol|oxed|ullet|ackslash|ecause|mod"),
    "\t": ("t", "heta|imes|o|an|anh|ext|extbf|extit|extrm|extstyle|frac|op|au|ilde|herefore|riangle"),
    "\r": ("r", "ight|ho|angle|ightarrow|m|floor|ceil|vert|brace"),
    "\n": ("n", "eq|e|abla|u|eg|ot|otin|mid|ewline|olimits"),
}


def repair_latex_escapes(text: str) -> str:
    return INVALID_ESCAPE.sub(lambda m: m.group(0) if m.group(0) == "\\\\" else "\\\\" + m.group(0)[1:], text)


def _open_math(before: str) -> bool:
    line = before[before.rfind("\n") + 1:]
    return len(re.findall(r"(?<!\\)\$\$|(?<!\\)\$", line)) % 2 == 1


def unescape_newlines(text: str) -> str:
    out, i = [], 0
    for x in re.finditer(r"\\?\\n", text):
        out.append(text[i:x.start()])
        latex = re.match(rf"(?:{LATEX_AFTER_ESCAPE[chr(10)][1]})(?![A-Za-z])", text[x.end():])
        out.append(x.group(0) if latex and _open_math("".join(out)) else "\n")
        i = x.end()
    out.append(text[i:])
    return "".join(out)


def restore_latex(s: str) -> str:
    out: List[str] = []
    for i, ch in enumerate(s):
        if ch in LATEX_AFTER_ESCAPE:
            letter, rest = LATEX_AFTER_ESCAPE[ch]
            if re.match(rf"(?:{rest})(?![A-Za-z])", s[i + 1:]):
                prev = out[-1][-1] if out else "\n"
                if (ch in "\f\b" or (ch in "\t\r" and prev not in "\n\t")
                        or (ch == "\n" and _open_math("".join(out)))):
                    out.append("\\" + letter)
                    continue
        out.append(ch)
    return "".join(out)


def _restore_latex_in(value):
    if isinstance(value, str):
        return restore_latex(value)
    if isinstance(value, list):
        return [_restore_latex_in(v) for v in value]
    if isinstance(value, dict):
        return {k: _restore_latex_in(v) for k, v in value.items()}
    return value


SPACE_BEFORE_PRIME = r"(?<!\\)\\(?:[,:;! >]|quad|qquad|thinspace|medspace|thickspace|negthinspace)\s*(?='{0})"


def katex_safe(text: str, code: bool = False) -> str:
    return re.sub(SPACE_BEFORE_PRIME.format(r"[\w(]" if code else ""), "", text)


def katex_safe_outputs(outputs) -> None:
    for o in outputs:
        data = o.get("data") or {}
        for kind in ("text/markdown", "text/latex"):
            if isinstance(data.get(kind), str):
                data[kind] = katex_safe(data[kind])


def _parse_json(raw: str) -> dict:
    return _restore_latex_in(_decode_json(raw))


def _decode_json(raw: str) -> dict:
    text = repair_latex_escapes(str(raw).strip())

    try:
        return json.loads(text)
    except Exception:
        pass

    cleaned = re.sub(r"^```(?:json)?\s*\n?", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\n?```\s*$", "", cleaned)
    try:
        return json.loads(cleaned)
    except Exception:
        pass

    s = text.find("{")
    e = text.rfind("}")
    if s != -1 and e > s:
        candidate = text[s:e+1]
        try:
            return json.loads(candidate)
        except Exception:
            pass

    sl = text.find("[")
    el = text.rfind("]")
    if sl != -1 and el > sl:
        candidate = text[sl:el+1]
        try:
            return json.loads(candidate)
        except Exception:
            pass

    return json.loads(text)


PED_DIMENSIONS = (
    "implicit_question_answered", "tone_match", "language_consistency",
    "level_appropriateness", "no_meta_commentary",
    "purpose_stated", "intuition_built", "visualization_explained", "summary_recaps_learning",
)

ANSWER_CHECK_PASS = ("verified", "unverifiable", "unchecked")


def decide_pedagogical_status(evaluation: Dict[str, Any], llm_status: str, iteration: int, max_iter: int,
                              answer_check: str = "unchecked", notation_ok: bool = True):
    scores = evaluation.get("dimension_scores")
    if isinstance(scores, dict) and scores:
        failed = [d for d in PED_DIMENSIONS if scores.get(d) is not True]
    elif llm_status == "unparseable":
        failed = ["validator_output_unparseable"]
    else:
        failed = ["dimension_scores_missing"]
    if answer_check not in ANSWER_CHECK_PASS:
        failed.append(f"conclusion_matches_answer ({answer_check})")
    if not notation_ok:
        failed.append("latex_notation")
    if not failed:
        return "approved", []
    return ("rejected" if iteration >= max_iter else "needs_narrative_revision"), failed


def claim_symbols(claim: dict) -> List[str]:
    objects = claim.get("objects") or {}
    names = list(claim.get("vars") or [])
    for key in ("var", "unknowns"):
        value = objects.get(key)
        names += value if isinstance(value, list) else [value] if value else []
    return [n for n in dict.fromkeys(str(n) for n in names) if re.fullmatch(r"[A-Za-z_]\w*", n)]


def stated_answer_code(claim: dict, text: str) -> str:
    names = claim_symbols(claim)
    header = f"var({' '.join(names)!r})\n" if names else ""
    fn = str((claim.get("objects") or {}).get("function") or "")
    if re.fullmatch(r"[A-Za-z_]\w*", fn):
        header += f"{fn} = function({fn!r})\n"
    return f"{header}FINAL_ANSWER = {text}"


def check_stated_answer(claim: Optional[dict], stated: Any) -> Dict[str, Any]:
    if not claim:
        return {"status": "unchecked", "stated": stated, "detail": "no FormalClaim, so the conclusion cannot be checked"}
    if stated is None or not str(stated).strip() or str(stated).strip().lower() in ("null", "none"):
        return {"status": "missing", "stated": None, "detail": "the conclusion does not state a final answer"}
    text = str(stated).strip()
    if "\n" in text or "\r" in text or len(text) > 2000:
        return {"status": "unreadable", "stated": text, "detail": "the stated answer is not a single Sage expression"}
    verdict = verify(claim, stated_answer_code(claim, text), runner=select_runner())
    status = {"verified": "verified", "unverifiable": "unverifiable", "incorrect": "incorrect"}.get(
        verdict.status, "unreadable")
    return {"status": status, "stated": text, "detail": verdict.status}


def stated_answer_feedback(check: Dict[str, Any]) -> str:
    if check["status"] == "missing":
        return ("The summary cell does not state the final answer. State it explicitly, "
                "taken from the result displayed by the FINAL_ANSWER code cell.")
    if check["status"] == "incorrect":
        return (f"The summary cell states the final answer as {check['stated']}, which the verifier found to be "
                "incorrect. Rewrite the summary so it states exactly the result displayed by the FINAL_ANSWER "
                "code cell, and make the step explanations agree with the code outputs.")
    return (f"The final answer stated in the summary could not be read ({check['stated']!r}). State the final "
            "answer explicitly and unambiguously, exactly as displayed by the FINAL_ANSWER code cell.")


MATH_FAILURES = ("incorrect", "format_error", "execution_error")
FORMAT_SCOPE = ("That required form applies to FINAL_ANSWER only. Keep each ANSWERS entry in the form its blank asks "
                "for: a blank after 'y =' needs an expression in x, not a number.")
MODELER_CONVENTIONS = ("Conventions unless the problem states otherwise: vectors are column vectors and L_A(x) = A*x, "
                       "also when the problem asks for a row space.")
MATH_RANK = {"verified": 3, "unverifiable": 2, None: 2, "format_error": 1}


def iteration_rank(ran: bool, answers_problem: Optional[str], math_status: Optional[str], n_failed: int) -> tuple:
    """Orders technical iterations so a rejected run keeps its best notebook, not its last one."""
    return (ran, answers_problem is None, MATH_RANK.get(math_status, 0), -n_failed)


def prose_fixes_of(evaluation: Dict[str, Any]) -> Optional[str]:
    text = str(evaluation.get("prose_fixes") or "").strip()
    return None if text.lower() in ("", "null", "none") else text


# style problems: still sent to the writer as feedback, but they never block technical approval
ADVISORY_STRUCTURE = ("long_code_cell",)


def decide_technical_status(llm_status: str, banned_calls: List[Dict[str, Any]], math_status: Optional[str],
                            iteration: int, max_iter: int, notebook_written: bool = True,
                            answers_problem: Optional[str] = None, structure_problems: Optional[List[str]] = None,
                            review_status: Optional[str] = None):
    if not notebook_written:
        return ("rejected" if iteration >= max_iter else "needs_technical_revision"), ["notebook_not_written"]
    failed = [f"structure: {p}" for p in structure_problems or [] if p not in ADVISORY_STRUCTURE]
    if answers_problem:
        failed.append(f"answers: {answers_problem}")
    if banned_calls:
        failed.append("banned_calls")
    # format_error often means the claim does not cover the blanks; the math review judges the answers instead
    if math_status in MATH_FAILURES and math_status != "format_error":
        failed.append(f"verifier: {math_status}")
    if review_status not in (None, "approved", "invalid"):  # a reviewer that could not judge does not block
        failed.append(f"math_review: {review_status}")
    if llm_status == "unparseable":
        failed.append("evaluator_output_unparseable")
    elif llm_status != "technical_approved":
        failed.append(f"evaluator: {llm_status or 'status_missing'}")
    if not failed:
        return "technical_approved", []
    return ("rejected" if iteration >= max_iter else "needs_technical_revision"), failed


def should_review_claim(math_status: Optional[str], ran: bool, answers_problem: Optional[str], llm_tech: str,
                        already_reviewed: bool) -> bool:
    """An 'incorrect' verdict on a notebook that ran, answered every blank and passed review often means the claim is wrong."""
    return math_status == "incorrect" and ran and not answers_problem and llm_tech == "technical_approved" \
        and not already_reviewed


MAX_FIGURE_CHECKS = 3


def check_figures(nb, client=None) -> Dict[str, Any]:
    figures = [(i, o["data"]["image/png"]) for i, c in enumerate(nb.cells) if c.cell_type == "code"
               for o in c.get("outputs", []) if "image/png" in (o.get("data") or {})]
    if not figures:
        return {"status": "no_figures", "issues": [], "usage": {}}
    prose = {i for i, c in enumerate(nb.cells) if c.cell_type == "markdown" and _role(c) == "visualization"}
    for i, _ in figures:
        prose.update(list(j for j in range(i + 1, len(nb.cells)) if nb.cells[j].cell_type == "markdown")[:1])
    text = "\n\n".join(f"[text cell {i}]\n{nb.cells[i].source}" for i in sorted(prose))
    prompt = ("Below is the text of a lesson that describes the figure(s) attached after it. Check every factual "
              "statement the text makes about a figure (what is drawn, where points lie, which curve is which, "
              "colors, shaded regions, axis ranges) against the image. Ignore style.\n\n" + text +
              '\n\nReturn ONLY JSON: {"consistent": true | false, "issues": ["<the wrong statement and what the '
              'figure actually shows>"]}')
    content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
    for n, (_, png) in enumerate(figures[:MAX_FIGURE_CHECKS], 1):
        content.append({"type": "text", "text": f"Figure {n}:"})
        content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png}"}})
    usage: Dict[str, int] = {}
    try:
        if client is None:
            from openai import OpenAI
            client = OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(model=OPENAI_MODEL.removeprefix("openai/"),
                                                  messages=[{"role": "user", "content": content}])
        u = getattr(response, "usage", None)
        usage = {f: int(getattr(u, f, 0) or 0) for f in ("prompt_tokens", "completion_tokens", "total_tokens")}
        usage["successful_requests"] = 1
        verdict = _parse_json(response.choices[0].message.content)
        issues = [str(x) for x in verdict.get("issues") or []]
        consistent = verdict["consistent"] is True
    except Exception as e:
        return {"status": "error", "issues": [], "error": f"{type(e).__name__}: {e}", "usage": usage}
    return {"status": "consistent" if consistent else "inconsistent", "issues": issues, "usage": usage}


LOCK_KEY = "mas_locked"
PROBLEM_STATEMENT_LOCK = "problem_statement"
DEFAULT_NOTEBOOK = "output_tutorial.ipynb"
_RUN: Dict[str, Any] = {"question": DEFAULT_QUESTION, "notebook_path": DEFAULT_NOTEBOOK, "usage": {},
                        "timings": {}}

USAGE_FIELDS = ("prompt_tokens", "cached_prompt_tokens", "completion_tokens", "reasoning_tokens",
                "total_tokens", "successful_requests")


def _nb_path(path: Optional[str] = None) -> str:
    return path or _RUN["notebook_path"]


def _llm_usage(agent) -> Dict[str, int]:
    getter = getattr(getattr(agent, "llm", None), "get_token_usage_summary", None)
    usage = getter() if callable(getter) else None
    return {f: int(getattr(usage, f, 0) or 0) for f in USAGE_FIELDS}


def _add_time(stage: str, start: float) -> None:
    _RUN["timings"][stage] = round(_RUN["timings"].get(stage, 0) + time.perf_counter() - start, 1)


def _kickoff(agent, task, stage: str, verbose: bool = True) -> str:
    start = time.perf_counter()
    before = _llm_usage(agent)
    try:
        out = Crew(agents=[agent], tasks=[task], verbose=verbose).kickoff()
    except ConnectionError as e:
        print(f"  OpenAI connection failed ({e}) — retrying once.")
        out = Crew(agents=[agent], tasks=[task], verbose=verbose).kickoff()
    after = _llm_usage(agent)
    _add_time(stage, start)
    for f in USAGE_FIELDS:
        _RUN["usage"][f] = _RUN["usage"].get(f, 0) + max(after[f] - before[f], 0)
    return str(out)


ROLE_KEY = "mas_role"
ROLES = ("purpose", "intuition", "approach", "step", "visualization", "check", "summary")
SETUP_LOCK = "setup"
SETUP_CODE = r'''from IPython.display import display, Markdown, Math
import operator


_ESC = {**{c: "\\" + c for c in "{}_#%&$"}, "\\": r"\textbackslash{}", "^": r"\^{}", "~": r"\~{}"}


def _has_text(v):
    return isinstance(v, (str, bool)) or isinstance(v, (list, tuple)) and any(_has_text(t) for t in v)


def _tex(v):
    if isinstance(v, (str, bool)):
        return r"\text{" + "".join(_ESC.get(c, c) for c in str(v)) + "}"
    if isinstance(v, (list, tuple)) and _has_text(v):
        left, right = ("[", "]") if isinstance(v, list) else ("(", ")")
        return r"\left" + left + ", ".join(_tex(t) for t in v) + r"\right" + right
    return latex(v)


def show_step(label, *values):
    display(Markdown(f"**{label}**"))
    for v in values:
        display(Math(_tex(v)))


_FLIP = {operator.lt: operator.gt, operator.gt: operator.lt, operator.le: operator.ge, operator.ge: operator.le}


def scale(rel, c):
    op = rel.operator()
    if c < 0:
        op = _FLIP.get(op, op)
    return op(rel.lhs()*c, rel.rhs()*c)


def isolate(rel, x):
    d = (rel.lhs() - rel.rhs()).expand()
    if d.degree(x) != 1:
        raise ValueError("isolate needs a relation linear in x")
    a = d.coefficient(x)
    collected = rel.operator()(a*x, -d.subs({x: 0}))
    return [rel, collected, scale(collected, 1/a)]'''


BARE_COMMAND = re.compile(r"\\(?:[A-Za-z]+|[!,;:])")
LEAD_IN = re.compile(r"[A-Za-z0-9=+\-*/^_<>']+$")
BLANK_MATH = r"\boxed{(%d)}\ \underline{\quad}"


def _lead_in_start(s: str, start: int, floor: int) -> int:
    """Moves a run's start back over an attached lead-in such as 'z=' or '5x+', but never over a word."""
    m = LEAD_IN.search(s, floor, start)
    if m and any(c in "=+-*/<>^_" for c in m.group()) and not re.search(r"[A-Za-z]{2}", m.group()):
        return m.start()
    return start


def _math_start(s: str, j: int) -> bool:
    c = s[j]
    if s.startswith("[ANS]", j):
        return False
    if c in "([":
        return j + 1 < len(s) and (s[j + 1].isdigit() or s[j + 1] in "\\-" or _math_start(s, j + 1))
    if c.isalpha():
        return not s[j + 1:j + 2].isalpha() and not s[j + 1:].lstrip()[:1].isalpha()
    return bool(BARE_COMMAND.match(s, j)) or c.isdigit() or c in "=+-*/^_|<>{"


def _bare_latex_end(s: str, start: int) -> Optional[int]:
    """End of the bare LaTeX run starting at the command at s[start]; None if its brackets do not balance."""
    i, depth, n = start, 0, len(s)
    while i < n:
        c = s[i]
        m = BARE_COMMAND.match(s, i)
        if m:
            name = m.group()[1:]
            if name in ("end", "right") and depth == 0:
                break
            depth += (name in ("begin", "left")) - (name in ("end", "right"))
            i = m.end()
            if name in ("left", "right") and s[i:i + 2] in ("\\{", "\\}"):
                i += 2
            elif name in ("left", "right") and s[i:i + 1] and s[i] in ".()[]|":
                i += 1
        elif c in "{([" and not (depth == 0 and s.startswith("[ANS]", i)):
            depth, i = depth + 1, i + 1
        elif c in "})]":
            if depth == 0:
                break
            depth, i = depth - 1, i + 1
        elif depth > 0:
            i += 2 if s.startswith("\\\\", i) else 1
        elif c.isspace():
            j = i
            while j < n and s[j].isspace():
                j += 1
            if j >= n or not _math_start(s, j):
                break
            i = j
        elif c in ".,;:!?" and (i + 1 >= n or s[i + 1].isspace()):
            break
        elif c.isalpha() and s[i + 1:i + 2].isalpha():
            break
        elif c.isalnum() or c in "=+-*/^_|<>'.,":
            i += 1
        else:
            break
    return i if depth == 0 else None


def delimit_bare_latex(text: str) -> str:
    """Wraps LaTeX written outside $...$ in $...$ and numbers the [ANS] blanks, in math or in prose."""
    counter = iter(range(1, 100000))

    def blanks(seg: str, in_math: bool) -> str:
        return re.sub(r"\[ANS\]", lambda _: (BLANK_MATH if in_math else "**(%d)** \\_\\_\\_") % next(counter), seg)

    def free(seg: str) -> str:
        out, i = [], 0
        while True:
            m = BARE_COMMAND.search(seg, i)
            if not m:
                return "".join(out) + blanks(seg[i:], False)
            end = _bare_latex_end(seg, m.start())
            # a stray \right or \end gives an empty run; skipping it keeps the loop moving
            if end is None or end <= m.start():
                out.append(blanks(seg[i:m.end()], False))
                i = m.end()
            else:
                start = _lead_in_start(seg, m.start(), i)
                out.append(blanks(seg[i:start], False) + "$" + blanks(seg[start:end], True) + "$")
                i = end

    out, pos = [], 0
    for m in MATH_DELIMITED.finditer(text):
        out.append(free(text[pos:m.start()]) + blanks(m.group(), True))
        pos = m.end()
    return "".join(out) + free(text[pos:])


def problem_statement_markdown(question: str) -> str:
    return f"## Problem\n\n{delimit_bare_latex(question.strip())}"


def problem_statement_cell(question: str):
    cell = new_markdown_cell(problem_statement_markdown(question))
    cell.metadata[LOCK_KEY] = PROBLEM_STATEMENT_LOCK
    return cell


def setup_cell():
    cell = new_code_cell(SETUP_CODE)
    cell.metadata[LOCK_KEY] = SETUP_LOCK
    return cell


def _is_locked(cell) -> bool:
    return bool(cell.get("metadata", {}).get(LOCK_KEY))


def _role(cell) -> str:
    return str(cell.get("metadata", {}).get(ROLE_KEY, ""))


def _signature(cells) -> List[tuple]:
    return [(c.cell_type, c.source, c.get("metadata", {}).get(LOCK_KEY)) for c in cells]


def enforce_structure(nb, question: str, setup: bool = True) -> List[str]:
    changes = []
    before = _signature(nb.cells)
    rest = [c for c in nb.cells if not _is_locked(c)]
    lead = []
    while rest and rest[0].cell_type == "markdown" and _role(rest[0]) == "purpose":
        lead.append(rest.pop(0))
    if (not lead and rest and rest[0].cell_type == "markdown" and not _role(rest[0])
            and rest[0].source.lstrip().startswith("# ")):
        rest[0].metadata[ROLE_KEY] = "purpose"
        lead.append(rest.pop(0))
        changes.append("treated the leading title cell as the lesson purpose")
    nb.cells = lead + [problem_statement_cell(question)] + ([setup_cell()] if setup else []) + rest
    if _signature(nb.cells) != before:
        fixed = "the fixed problem statement" + (" and setup cell" if setup else "")
        changes.append(f"placed {fixed} after the lesson purpose" if lead else f"placed {fixed} at the top")
    return changes


def enforce_problem_statement(nb, question: str) -> List[str]:
    return enforce_structure(nb, question, setup=False)


STRUCTURE_FEEDBACK = {
    "purpose_missing": ('Start the notebook with a markdown cell with "role": "purpose" (lesson title, What you will '
                        'learn, why it matters); the problem statement is inserted right after it automatically.'),
    "intuition_missing": ('Add a markdown cell with "role": "intuition" ("## The big idea"): a concrete daily-life '
                          'scene with real objects and numbers, in plain words, mapped part by part to the math, '
                          'with where the analogy stops working.'),
    "summary_missing": ('End the notebook with a markdown cell with "role": "summary" ("## Summary": the answer to '
                        'every part, What you learned, Watch out for). It must be the very last cell, after the '
                        'FINAL_ANSWER code cell.'),
    "visualization_missing": ('No figure was produced. Add a code cell with "role": "visualization" that builds a 2D '
                              'graphic (plot, parametric_plot, implicit_plot, contour_plot, region_plot, list_plot, '
                              'plot_vector_field, points, line, arrow, ...) and calls .show() on it, with a markdown '
                              'cell before it saying what to look for. Do not use plot3d.'),
    "print_used": ('Do not use print(). Display every result as rendered math with show_step("label", value) from '
                   'the setup cell, or show(value); use display(Markdown("...")) for a sentence.'),
    "notebook_did_not_run": "The notebook did not run to the end; every code cell must run without errors.",
    "output_not_latex": ('A displayed output contains math written as plain text. Write math in show_step labels and '
                         'display(Markdown(...)) text as LaTeX, e.g. show_step(r"Derivative $f\'(x)$", d), and pass '
                         'expressions as values so they are rendered with latex().'),
    "output_verbatim": ('A displayed output is typewriter text because a string was passed to latex() or show_step. '
                        'Put the words in the show_step label, or write them as \\text{...} inside a LaTeX value; '
                        'pass only expressions, numbers and sets as values.'),
    "silent_code_cell": ('Every code cell must end with show_step(...) or .show() so the student sees its result '
                         'without running anything; merge pure-assignment lines into the cell that displays them.'),
    "long_code_cell": ('Keep each code cell to at most 8 lines (12 for a figure): write routine algebra in fewer lines '
                       'and show only the key results; keep 3-5 steps in total.'),
}


MATH_DELIMITED = re.compile(r"\$\$.*?\$\$|\$[^$\n]+?\$|\\\(.*?\\\)|\\\[.*?\\\]", re.DOTALL)
PLAIN_MATH = (
    re.compile(r"[A-Za-z0-9)\]]\s*\^\s*[-\w({]"),
    re.compile(r"\b(?:sqrt|sin|cos|tan|cot|sec|csc|arcsin|arccos|arctan|sinh|cosh|tanh|ln|log|exp)\s*\("),
    re.compile(r"(?<![*\w])(?:\d+|[A-Za-z])\s*\*\s*(?:\d+|[A-Za-z(])(?![*\w])"),
    re.compile(r"<=|>=|!=|=<|=>"),
    re.compile(r"[≤≥≠√π∞∫∑∏±×÷⇒∈∉∪∩⊆⊂ℝ]"),
    re.compile(r"(?<![\w$\\])[A-Za-z]\s*(?:<|>|=)\s*-?\d"),
    re.compile(r"(?<![\w./])\d+\s*/\s*\d+(?![\w./])"),
)


def plain_math(text: str, limit: int = 4) -> List[str]:
    t = re.sub(r"```.*?```", " ", str(text), flags=re.DOTALL)
    t = MATH_DELIMITED.sub(" ", t)
    t = re.sub(r"`([^`\n]+)`", r" \1 ", t)
    t = t.replace("**", " ").replace("__", " ")
    hits: List[str] = []
    for pattern in PLAIN_MATH:
        for m in pattern.finditer(t):
            snippet = t[max(0, m.start() - 12):m.end() + 12].strip().replace("\n", " ")
            if snippet not in hits:
                hits.append(snippet)
    return hits[:limit]


def notation_issues(nb) -> List[Dict[str, Any]]:
    issues = []
    for i, c in enumerate(nb.cells):
        if c.cell_type == "markdown" and not _is_locked(c):
            hits = plain_math(c.source)
            if hits:
                issues.append({"cell": i, "plain_text_math": hits})
    return issues


def notation_feedback(issues: List[Dict[str, Any]]) -> str:
    cells = "; ".join(f"cell {x['cell']}: " + ", ".join(repr(h) for h in x["plain_text_math"]) for x in issues)
    return ("Write all mathematics in LaTeX ($...$ inline, $$...$$ displayed), never as plain text, Unicode symbols "
            f"or inside backticks. Plain-text math found in {cells}.")


def output_plain_math(nb) -> List[str]:
    hits = []
    for c in nb.cells:
        if c.cell_type == "code" and not _is_locked(c):
            for o in c.get("outputs", []):
                text = (o.get("data") or {}).get("text/markdown")
                if text:
                    hits += plain_math(text)
    return hits


VERBATIM = re.compile(r"\\(?:verb|texttt|mathtt)\b")


def output_verbatim(nb) -> List[str]:
    hits = []
    for c in nb.cells:
        if c.cell_type == "code" and not _is_locked(c):
            for o in c.get("outputs", []):
                text = (o.get("data") or {}).get("text/latex")
                if text and VERBATIM.search(text):
                    hits.append(text.strip()[:80])
    return hits


def has_figure(cell) -> bool:
    return any("image/png" in (o.get("data") or {}) for o in cell.get("outputs", []))


def check_structure(nb, outputs_embedded: bool = True) -> List[str]:
    problems = []
    cells = nb.cells
    problem_at = next((i for i, c in enumerate(cells)
                       if c.get("metadata", {}).get(LOCK_KEY) == PROBLEM_STATEMENT_LOCK), None)
    purpose = [i for i, c in enumerate(cells) if c.cell_type == "markdown" and _role(c) == "purpose"]
    if not purpose or problem_at is None or purpose[0] > problem_at:
        problems.append("purpose_missing")
    if not any(c.cell_type == "markdown" and _role(c) == "intuition" for c in cells):
        problems.append("intuition_missing")
    if not cells or cells[-1].cell_type != "markdown" or _role(cells[-1]) != "summary":
        problems.append("summary_missing")
    if not outputs_embedded:
        problems.append("notebook_did_not_run")
    elif not any(c.cell_type == "code" and has_figure(c) for c in cells):
        problems.append("visualization_missing")
    if any(c.cell_type == "code" and not _is_locked(c) and re.search(r"\bprint\s*\(", c.source) for c in cells):
        problems.append("print_used")
    if outputs_embedded and output_plain_math(nb):
        problems.append("output_not_latex")
    if outputs_embedded and output_verbatim(nb):
        problems.append("output_verbatim")
    if outputs_embedded:
        code = [c for c in cells if c.cell_type == "code" and not _is_locked(c)]
        if any(not c.get("outputs") for c in code):
            problems.append("silent_code_cell")
        if any(sum(bool(line.strip()) for line in c.source.splitlines()) > (12 if _role(c) == "visualization" else 8)
               for c in code):
            problems.append("long_code_cell")
    return problems


def outputs_text(cell, limit: int = 600) -> str:
    parts = []
    for o in cell.get("outputs", []):
        if o.get("output_type") == "stream":
            parts.append(o.get("text", ""))
        elif o.get("output_type") == "error":
            parts.append(f"{o.get('ename', '')}: {o.get('evalue', '')}")
        else:
            d = o.get("data") or {}
            parts.append("[figure]" if "image/png" in d
                         else d.get("text/markdown") or d.get("text/latex") or d.get("text/plain", ""))
    text = "\n".join(p.strip() for p in parts if p and p.strip())
    return text[:limit] + (" ..." if len(text) > limit else "")


METHOD_ONLY = ("trig_reduce", "trig_expand", "trig_simplify", "simplify_trig", "simplify_full", "full_simplify",
               "simplify_rational", "rational_simplify", "simplify_log", "log_simplify", "canonicalize_radical",
               "simplify_factorial", "factorial_simplify", "expand_trig", "expand_log", "log_expand",
               "expand_rational", "collect", "collect_common_factors", "coefficient", "coefficients",
               "partial_fraction", "combine", "roots", "subs", "substitute", "reduce_trig")


def _defined_names(source: str) -> set:
    return set(re.findall(r"^\s*def\s+(\w+)", source, re.M)) | set(re.findall(r"^\s*(\w+)\s*=(?!=)", source, re.M))


def _calls(source: str, names, skip: set = frozenset()) -> List[Dict[str, Any]]:
    import io
    import tokenize
    names = [n for n in names if n not in skip]
    if not names:
        return []
    try:
        toks = [t for t in tokenize.generate_tokens(io.StringIO(source).readline)
                if t.type not in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)]
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return [{"name": n, "start": None} for n in re.findall(rf"(?<![\w.])({'|'.join(names)})\s*\(", source)]
    lines = source.splitlines(keepends=True)
    offset = lambda pos: sum(len(l) for l in lines[:pos[0] - 1]) + pos[1]
    calls = []
    for k, t in enumerate(toks[:-1]):
        if (t.type != tokenize.NAME or t.string not in names
                or toks[k + 1].string != "(" or (k and toks[k - 1].string in (".", "def"))):
            continue
        depth, commas, end, after = 0, [], None, ""
        for j, u in enumerate(toks[k + 1:], start=k + 1):
            if u.string in "([{" and u.type == tokenize.OP:
                depth += 1
            elif u.string in ")]}" and u.type == tokenize.OP:
                depth -= 1
                if depth == 0:
                    end = offset(u.start)
                    after = toks[j + 1].string if j + 1 < len(toks) else ""
                    break
            elif u.string == "," and depth == 1:
                commas.append(offset(u.start))
        calls.append({"name": t.string, "start": offset(t.start), "open": offset(toks[k + 1].start),
                      "end": end, "commas": commas, "after": after})
    return calls


def _call_args(source: str, call: Dict[str, Any]) -> List[str]:
    bounds = [call["open"]] + call["commas"] + [call["end"]]
    return [source[a + 1:b].strip() for a, b in zip(bounds, bounds[1:])]


def _method_calls(source: str, skip: set = frozenset()) -> List[Dict[str, Any]]:
    return _calls(source, METHOD_ONLY, skip)


APPLIED_FUNCTION = re.compile(r"^[ \t]*(\w+)[ \t]*=[ \t]*function\(\s*['\"]\w+['\"]\s*\)\(([\w\s,]+)\)[ \t]*$", re.M)


def applied_functions(source: str) -> Dict[str, List[str]]:
    found = {}
    for name, args in APPLIED_FUNCTION.findall(source):
        if len(re.findall(rf"^[ \t]*{name}[ \t]*=(?!=)", source, re.M)) == 1:
            found[name] = [a.strip() for a in args.split(",") if a.strip()]
    return found


def fix_applied_function_calls(source: str, applied: Dict[str, List[str]]) -> tuple:
    fixed, skip = [], set()
    for _ in range(50):
        call = next((c for c in _calls(source, applied, skip)
                     if c["start"] is not None and c["end"] is not None and c["after"] != "="), None)
        if call is None:
            break
        args, params = _call_args(source, call), applied[call["name"]]
        if len(args) != len(params) or any(re.match(r"^\w+\s*=(?!=)", a) for a in args):
            skip.add(call["name"])
            continue
        if args == params:
            new = call["name"]
        else:
            new = f"{call['name']}.subs(" + ", ".join(f"{p}={a}" for p, a in zip(params, args)) + ")"
        source = source[:call["start"]] + new + source[call["end"] + 1:]
        fixed.append(f"{call['name']}({', '.join(args)})")
    return source, fixed


def fix_method_calls(source: str, skip: set = frozenset()) -> tuple:
    fixed = []
    for _ in range(50):
        call = next((c for c in _method_calls(source, skip) if c["start"] is not None and c["end"] is not None), None)
        if call is None:
            break
        args = _call_args(source, call)
        if not args[0]:
            break
        receiver = args[0] if re.fullmatch(r"[\w.]+", args[0]) else f"({args[0]})"
        rest = ", ".join(a for a in args[1:] if a)
        source = source[:call["start"]] + f"{receiver}.{call['name']}({rest})" + source[call["end"] + 1:]
        fixed.append(call["name"])
    return source, fixed


def method_call_feedback(names: List[str]) -> str:
    listed = ", ".join(sorted(set(names)))
    return (f"These Sage operations exist only as methods, not as functions: {listed}. "
            "Call them on the expression, e.g. expr.trig_reduce(), expr.simplify_full(), expr.collect(x), "
            "expr.subs(x=2).")


def detect_banned_functions(notebook_path: Optional[str] = None) -> List[Dict[str, Any]]:
    notebook_path = _nb_path(notebook_path)
    if not os.path.exists(notebook_path):
        return []

    with open(notebook_path, "r", encoding="utf-8") as f:
        nb = nbformat.read(f, as_version=4)

    violations = []
    banned_pattern = re.compile(r"\b(solve|desolve|find_root|solve_ineq)\s*\(")
    rational_base_pattern = re.compile(r"\bRational\s*\(\s*[^(),]+,\s*[^()]+\)")
    defined = _defined_names("\n".join(c.source for c in nb.cells if c.cell_type == "code"))
    for i, cell in enumerate(nb.cells):
        if cell.cell_type == "code":
            matches = banned_pattern.findall(cell.source)
            matches += ["Rational(a, b)"] * len(rational_base_pattern.findall(cell.source))
            matches += [f"{c['name']}() as a function" for c in _method_calls(cell.source, defined)]
            if matches:
                violations.append({
                    "cell_index": i,
                    "banned_calls": matches,
                    "snippet": cell.source[:120],
                })
    return violations


MAX_REPL_RETRIES     = 3
REPL_OVERALL_TIMEOUT = 90

def _execute_sagemath(code: str) -> str:
    try:
        out, err = run_sagecell(code, timeout=REPL_OVERALL_TIMEOUT, retries=MAX_REPL_RETRIES)
    except Exception as e:
        return f"FAILED:\n{e}\nOUTPUT:\n"
    err, out = err.strip(), out.strip()
    return f"FAILED:\n{err}\nOUTPUT:\n{out}" if err else f"SUCCESS:\n{out}"


def deterministic_notebook_cleanup(notebook_path: Optional[str] = None) -> str:
    notebook_path = _nb_path(notebook_path)
    if not os.path.exists(notebook_path):
        return "MIDDLEWARE: File not found."

    with open(notebook_path, "r", encoding="utf-8") as f:
        nb = nbformat.read(f, as_version=4)

    changes = []
    all_code = "\n".join(c.source for c in nb.cells if c.cell_type == "code" and not _is_locked(c))
    defined = _defined_names(all_code)
    applied = applied_functions(all_code)
    for i, cell in enumerate(nb.cells):
        src = cell.source

        if cell.cell_type == "code":
            cleaned = re.sub(r"^```(?:python|sage|json)?\n?", "", src, flags=re.MULTILINE)
            cleaned = re.sub(r"\n?```$", "", cleaned, flags=re.MULTILINE).strip()
            if cleaned != src:
                cell.source = cleaned
                changes.append(f"Cell {i}: stripped code fences")
            if not _is_locked(cell):
                cell.source, fixed = fix_method_calls(cell.source, defined)
                if fixed:
                    changes.append(f"Cell {i}: rewrote {', '.join(fixed)}(...) as method call(s)")
                cell.source, subs = fix_applied_function_calls(cell.source, applied)
                if subs:
                    changes.append(f"Cell {i}: rewrote {', '.join(subs)} as .subs(...) on the applied function")

        if cell.cell_type == "markdown":
            cleaned = unescape_newlines(cell.source)
            if cleaned != cell.source:
                cell.source = cleaned
                changes.append(f"Cell {i}: unescaped newlines")

        for ent, ch in {
            "&#x27;": "'", "&amp;": "&", "&lt;": "<",
            "&gt;": ">", "&quot;": '"', "&#39;": "'",
        }.items():
            if ent in cell.source:
                cell.source = cell.source.replace(ent, ch)
                changes.append(f"Cell {i}: decoded {ent}")

        cleaned = cell.source.replace("\r\n", "\n").replace("\r", "\n")
        if cleaned != cell.source:
            cell.source = cleaned
            changes.append(f"Cell {i}: normalized line endings")

    changes += enforce_structure(nb, _RUN["question"])

    with open(notebook_path, "w", encoding="utf-8") as f:
        nbformat.write(nb, f)

    return f"MIDDLEWARE: {len(changes)} fix(es) applied: {'; '.join(changes)}" if changes else "MIDDLEWARE: Notebook clean."


def capture_answers(notebook_path: Optional[str] = None, code: Optional[str] = None) -> Dict[str, Any]:
    marker = f"__MAS_ANSWERS_{uuid.uuid4().hex[:12]}__"
    probe = (
        "\ntry:\n"
        "    _mas_answers = [str(_a) for _a in ANSWERS] if isinstance(ANSWERS, (list, tuple)) else 'not_a_list'\n"
        "except NameError:\n"
        "    _mas_answers = 'undefined'\n"
        f"print('{marker}' + repr(_mas_answers))\n"
    )
    if code is None:
        code = notebook_code(_nb_path(notebook_path))
    result = _execute_sagemath(code + probe)
    for line in result.splitlines():
        if line.startswith(marker):
            try:
                value = ast.literal_eval(line[len(marker):])
            except Exception:
                return {"answers": None, "error": "ANSWERS could not be read back"}
            if value == "undefined":
                return {"answers": None, "error": "ANSWERS is not defined"}
            if value == "not_a_list":
                return {"answers": None, "error": "ANSWERS is not a list"}
            return {"answers": value, "error": None}
    tail = "no ANSWERS output"
    if result.startswith("FAILED"):
        lines = [l.strip() for l in re.sub(r"\x1b\[[0-9;]*m", "", result.split("\nOUTPUT:")[0]).splitlines()]
        errors = [l for l in lines if re.match(r"^[A-Za-z_.]*(Error|Exception)\b", l)]
        tail = (errors or [l for l in lines if l] or ["unknown error"])[-1][:300]
    return {"answers": None, "error": f"the notebook did not run to the end: {tail}"}


def embed_notebook_outputs(notebook_path: Optional[str] = None) -> str:
    notebook_path = _nb_path(notebook_path)
    if not os.path.exists(notebook_path):
        return "ERROR: Notebook not found for output embedding."

    with open(notebook_path, "r", encoding="utf-8") as f:
        nb = nbformat.read(f, as_version=4)

    code_indices = [i for i, c in enumerate(nb.cells) if c.cell_type == "code"]
    if not code_indices:
        return "No code cells found to embed."

    BOUNDARY = f"__SAGECELL_SEP_{uuid.uuid4().hex[:12]}__"
    script = f'\nprint("{BOUNDARY}")\n'.join(
        nb.cells[idx].source for idx in code_indices
    ) + f'\nprint("{BOUNDARY}")'

    try:
        events = run_sagecell_rich(script, timeout=REPL_OVERALL_TIMEOUT, retries=MAX_REPL_RETRIES)
    except Exception as e:
        return f"Output embedding skipped due to REPL failure:\n{e}"
    errors = [e["text"] for e in events if e["type"] == "error"]
    per_cell = outputs_from_events(events, BOUNDARY, len(code_indices))
    embedded = figures = 0
    for j, cell_idx in enumerate(code_indices):
        nb.cells[cell_idx].execution_count = j + 1
        katex_safe_outputs(per_cell[j])
        nb.cells[cell_idx].outputs = per_cell[j]
        embedded += bool(per_cell[j])
        figures += sum("image/png" in (o.get("data") or {}) for o in per_cell[j])

    with open(notebook_path, "w", encoding="utf-8") as f:
        nbformat.write(nb, f)

    summary = f"Embedded outputs in {embedded}/{len(code_indices)} code cells ({figures} figure(s))"
    if errors:
        return f"FAILED: {summary}; the notebook raised an error:\n" + re.sub(r"\x1b\[[0-9;]*m", "", errors[-1])[-800:]
    return f"SUCCESS: {summary}."


def outputs_from_events(events: List[Dict[str, Any]], boundary: str, n_cells: int) -> List[List[Any]]:
    segments: List[List[tuple]] = [[] for _ in range(n_cells)]
    i = 0
    for e in events:
        if e["type"] == "stream":
            for piece in re.split(r"(?<=\n)", e["text"]):
                if piece.strip() == boundary:
                    i += 1
                elif piece and i < n_cells:
                    segments[i].append(("stream", e["name"], piece))
        elif e["type"] == "display" and i < n_cells and e.get("data"):
            segments[i].append(("display", e["data"]))
        elif e["type"] == "error" and i < n_cells:
            segments[i].append(("error", e))
    result = []
    for seg in segments:
        outs = []
        for item in seg:
            if item[0] == "stream":
                if outs and outs[-1].output_type == "stream" and outs[-1].name == item[1]:
                    outs[-1].text += item[2]
                else:
                    outs.append(new_output("stream", name=item[1], text=item[2]))
            elif item[0] == "error":
                outs.append(new_output("error", ename=item[1].get("ename", ""), evalue=item[1].get("evalue", ""),
                                       traceback=item[1]["text"].splitlines()))
            else:
                outs.append(new_output("display_data", data=item[1]))
        result.append([o for o in outs if o.output_type != "stream" or o.text.strip()])
    return result


@tool("NotebookWriterTool")
def notebook_writer_tool(cells_json_str: str) -> str:
    """
    Parses a JSON array of {cell_type, source} objects and writes a valid
    SageMath Jupyter notebook to the tutorial notebook file.
    """
    try:
        cells_data = _parse_json(cells_json_str)
        if isinstance(cells_data, dict) and "cells" in cells_data:
            cells_data = cells_data["cells"]

        if not isinstance(cells_data, list):
            return "ERROR: Expected JSON array of cells or object with 'cells' array."

        nb = new_notebook()
        nb.metadata["kernelspec"] = {
            "display_name": "SageMath",
            "language":     "sage",
            "name":         "sagemath",
        }

        for cell in cells_data:
            src = cell.get("source", "")
            if isinstance(src, list):
                src = "".join(src)
            c_type = cell.get("cell_type", "markdown")
            src = katex_safe(src, code=c_type == "code")
            if c_type == "markdown":
                new = new_markdown_cell(src)
            elif c_type == "code":
                new = new_code_cell(src)
            else:
                continue
            role = str(cell.get("role", "")).strip().lower()
            if role:
                new.metadata[ROLE_KEY] = role
            nb.cells.append(new)

        changes = enforce_structure(nb, _RUN["question"])

        with open(_nb_path(), "w", encoding="utf-8") as f:
            nbformat.write(nb, f)
        note = f" Note: {'; '.join(changes)}." if changes else ""
        return ("SUCCESS: notebook saved successfully. The fixed problem statement and the setup code cell "
                "(which defines show_step) follow the purpose cell." + note)
    except Exception as e:
        return f"ERROR saving notebook: {e}"


@tool("NotebookMarkdownUpdaterTool")
def notebook_markdown_updater_tool(updates_json: str) -> str:
    """
    Updates ONLY the markdown narrative cells in the tutorial notebook.
    Preserves all code cells and pre-computed outputs intact.
    Input: JSON array of {"index": <int>, "source": "<markdown>"}.
    """
    try:
        updates = _parse_json(updates_json)
        if isinstance(updates, dict) and "updates" in updates:
            updates = updates["updates"]

        update_map = {
            item["index"]: item["source"]
            for item in updates
            if "index" in item and "source" in item
        }

        if not os.path.exists(_nb_path()):
            return "ERROR: the tutorial notebook does not exist."

        with open(_nb_path(), "r", encoding="utf-8") as f:
            nb = nbformat.read(f, as_version=4)

        changed, refused = 0, []
        for i, cell in enumerate(nb.cells):
            if cell.cell_type == "markdown" and i in update_map:
                if _is_locked(cell):
                    refused.append(i)
                    continue
                cell.source = katex_safe(update_map[i])
                changed += 1

        with open(_nb_path(), "w", encoding="utf-8") as f:
            nbformat.write(nb, f)

        note = (f" Cell(s) {refused} are the fixed problem statement and cannot be edited; "
                "explain or restate the problem in a later cell instead.") if refused else ""
        return f"SUCCESS: Updated {changed} markdown cell(s). Code cells and outputs preserved." + note
    except Exception as e:
        return f"ERROR updating markdown: {e}"


def notebook_json() -> str:
    try:
        if not os.path.exists(_nb_path()):
            return "ERROR: the tutorial notebook does not exist."
        with open(_nb_path(), "r", encoding="utf-8") as f:
            nb = nbformat.read(f, as_version=4)
        cells = []
        for i, c in enumerate(nb.cells):
            item = {"index": i, "type": c.cell_type, "role": _role(c), "locked": _is_locked(c), "source": c.source}
            if c.cell_type == "code":
                item["outputs"] = outputs_text(c)
            cells.append(item)
        return json.dumps(cells, indent=2, ensure_ascii=False)
    except Exception as e:
        return f"ERROR reading notebook: {e}"


@tool("SageMathREPLTool")
def sagemath_repl_tool(code: str) -> str:
    """
    Executes a SageMath script against sagecell.sagemath.org WebSocket kernel.
    Returns 'SUCCESS:\\n<stdout>' or 'FAILED:\\n<traceback>'.
    """
    return _execute_sagemath(code)


modeler = Agent(
    role="Mathematical Modeler",
    goal="Turn the problem into a precise symbolic specification and a machine-checkable claim.",
    backstory="Mathematician who states variables, constraints and the exact question without solving it.",
    llm=LLM_FAST,
    verbose=True,
)

architect = Agent(
    role="Pedagogical Architect",
    goal="Plan the lesson: purpose, analogy, steps, figure and summary.",
    backstory="Experienced mathematics teacher who plans lessons a student can follow step by step.",
    llm=LLM_FAST,
    verbose=True,
)

cell_writer = Agent(
    role="Cell Writer and Assembler",
    goal="Write the lesson notebook: markdown explanations paired with SageMath code that runs.",
    backstory="Author of computational tutorials who writes correct, runnable SageMath.",
    llm=LLM_SMART,
    verbose=True,
    tools=[notebook_writer_tool],
)

narrative_reviser = Agent(
    role="Narrative Reviser and Pedagogical Editor",
    goal="Fix the markdown cells the Validator flagged; never touch code.",
    backstory="Editor who improves explanations, tone and analogies.",
    llm=LLM_SMART,
    verbose=True,
    tools=[notebook_markdown_updater_tool],
    max_iter=5,
)

evaluator = Agent(
    role="Evaluator and Technical QA Engineer",
    goal="Check that the code's displayed results are mathematically correct, and give exact fixes for errors.",
    backstory="Careful reviewer of SageMath code.",
    llm=LLM_SMART,
    verbose=True,
    tools=[sagemath_repl_tool],
    max_iter=6,
)

validator = Agent(
    role="Validator and Pedagogical Quality Gate",
    goal=f"Score the lesson text on {len(PED_DIMENSIONS)} teaching dimensions for this student.",
    backstory="Teacher who reviews lessons from the student's point of view.",
    llm=LLM_SMART,
    verbose=True,
)


def _independent_call(stage, role, prompt):
    agent = Agent(role=role, goal="Follow the task exactly and return only the requested JSON.",
                  backstory="You specialize in mathematical correctness and SageMath.", llm=LLM_SMART,
                  allow_delegation=False, verbose=False)
    task = Task(description=prompt, expected_output="Valid JSON only", agent=agent)
    return _kickoff(agent, task, stage, verbose=False)


def _check_spec(question, spec, claim, n_blanks):
    errors = validate_schema(spec.get("blank_schema", []), n_blanks)
    if errors:
        return {"status": "revise", "feedback": " ".join(errors)}
    for _ in range(2):  # an unreadable reply is an infrastructure failure: ask once more
        check = review_spec(question, dict(spec, formal_claim=claim), n_blanks,
                            lambda prompt: _independent_call("spec_review", "Specification Reviewer", prompt))
        if check["status"] != "invalid":
            break
    return check


def _repair_cells(indices, feedback):
    nb = nbformat.read(_nb_path(), as_version=4)
    prompt = f"""Repair the failing SageMath cells. Return only a JSON array of objects
like [{{"cell": 3, "source": "replacement source"}}]. Use the supplied zero-based indices.
Only these cells are editable: {indices}. Preserve the computation, units and intended lesson.
Fix root errors first. Do not change cells that failed only because a previous cell failed.
{SAGEMATH_RULES}
Feedback: {feedback}
Notebook: {notebook_json()}"""
    raw = _independent_call("cell_repair", "SageMath Cell Repairer", prompt)
    patches = _parse_json(raw)
    if not isinstance(patches, list) or not patches:
        raise ValueError("Expected a non-empty array of cell edits")
    revised = apply_patches(nb, patches, indices)
    changed = [i for i in indices if nb.cells[i].source != revised.cells[i].source]
    if not changed:
        raise ValueError("No valid edits to failing cells")
    nbformat.write(revised, _nb_path())
    return changed


class PipelineState:
    def __init__(self):
        self.math_spec:             dict = {}
        self.formal_claim:          Optional[dict] = None
        self.math_verdict:          str  = "not_run"
        self.math_p_correct:        Optional[float] = None
        self.scaffold:              dict = {}
        self.technical_iteration:   int  = 1
        self.pedagogical_iteration: int  = 1
        self.stated_answer:         Optional[str] = None
        self.stated_answer_check:   str  = "not_run"
        self.answers:               Optional[List[str]] = None
        self.answers_error:         Optional[str] = "not_run"
        self.notation_issues:       List[Dict[str, Any]] = []
        self.claim_revisions:       List[Dict[str, Any]] = []
        self.spec_reviews = []
        self.math_reviews = []
        self.cell_diagnostics = []
        self.cell_repairs = []
        self.figure_check:          Optional[Dict[str, Any]] = None


def run_pipeline(question: Optional[str] = None,
                 notebook_path: Optional[str] = None, n_blanks: Optional[int] = None,
                 max_tech: int = MAX_ATTEMPTS, max_ped: int = 2) -> Dict[str, Any]:
    if max_tech < 1:
        raise ValueError("At least one technical attempt is required")
    max_tech = min(max_tech, MAX_ATTEMPTS)
    print("Initializing SageMath Tutorial Pipeline (v4)...\n")
    state = PipelineState()

    q = question if question is not None else DEFAULT_QUESTION
    if n_blanks is None:
        n_blanks = q.count("[ANS]")
    _RUN.update(question=q, notebook_path=notebook_path or DEFAULT_NOTEBOOK, usage={}, timings={})
    run_start = time.perf_counter()
    if n_blanks:
        blanks_text = (
            f"The problem has {n_blanks} answer blank(s), shown as [ANS] and numbered (1) to ({n_blanks}) "
            "in the problem statement cell. Every blank must be answered."
        )
    else:
        blanks_text = "The problem has no numbered answer blanks."

    def model_problem(stage: str, review: str = ""):
        task1 = Task(
            description=f"""\
Problem: '{q}'
{blanks_text}
{schema_prompt(n_blanks)}
{review}
Identify the variables, equations or inequalities, domain constraints, the exact question, and
step-by-step solution strategies (no black-box solvers).

Also emit "formal_claim": a machine-checkable statement of the problem, written in
SageMath syntax (use abs() for |...|, ^ for powers, * for every multiplication).
Fields: "kind", "domain" (real, complex, rational or integer), "vars", "assumptions" (e.g. "x > 0"), "objects".
Pick exactly one "kind" from: {list(implemented_kinds())}
  inequality_solution (find all real x satisfying the inequalities; the list is a conjunction):
    {{"kind": "inequality_solution", "domain": "real", "vars": ["x"], "assumptions": [], "objects": {{"inequalities": ["<lhs> <op> <rhs>"], "var": "x"}}}}
  solution_set (find all solutions of equations):
    {{"kind": "solution_set", "domain": "real", "vars": [], "assumptions": [], "objects": {{"equations": ["<lhs> == <rhs>"], "unknowns": ["x"]}}}}
  equality (compute one value):
    {{"kind": "equality", "domain": "real", "vars": ["x"], "assumptions": [], "objects": {{"lhs_op": "integrate", "expr": "<f(x)>", "var": "x"}}}}
    lhs_op is one of: integrate, diff (add "order"), limit (add "point", optional "dir": "+" or "-"),
    definite_integral or sum (add "lower" and "upper"), simplify, evaluate.
  optimum (find a minimum or maximum; constraints use <, <=, >, >= or ==):
    {{"kind": "optimum", "domain": "real", "vars": ["x"], "assumptions": [], "objects": {{"objective": "<f(x)>", "sense": "min", "constraints": ["x >= 0"]}}}}
  inequality (prove or disprove that a statement holds on a region):
    {{"kind": "inequality", "domain": "real", "vars": ["x", "y"], "assumptions": [], "objects": {{"statement": "<lhs> >= <rhs>", "region": ["x > 0"]}}}}
  witness (linear algebra or ODE objects; "property" is eigenpair, kernel_basis, inverse, linear_solution, basis_of_span or ode_solution;
    matrices are lists of rows of strings or integers):
    {{"kind": "witness", "domain": "real", "vars": [], "assumptions": [], "objects": {{"property": "linear_solution", "matrix": [["1","2"],["3","4"]], "rhs": ["5","6"]}}}}
    {{"kind": "witness", "domain": "real", "vars": ["x"], "assumptions": [], "objects": {{"property": "ode_solution", "ode": "diff(y(x), x, 2) + y(x) == 0", "function": "y", "var": "x", "ics": [{{"order": 0, "at": "0", "value": "1"}}]}}}}
    (eigenpair, kernel_basis and inverse take only "matrix"; basis_of_span takes "vectors"; omit "ics" for a general solution)
  decomposition ("type" is factorization, partial_fractions, LU, QR, SVD or diagonalization; "target" is a polynomial string or a matrix;
    use domain "rational" for factoring or partial fractions over the rationals):
    {{"kind": "decomposition", "domain": "rational", "vars": ["x"], "assumptions": [], "objects": {{"type": "factorization", "target": "<polynomial>"}}}}
State the problem exactly as given. Never include the answer in formal_claim.
{MODELER_CONVENTIONS}
If the problem has several parts or blanks, formalise its single central computation.
If no kind fits the problem (for example a multiple-choice or conceptual question), set "formal_claim" to null.
List "approach_candidates" best first: the first entry is the approach you recommend.

The JSON below is an EXAMPLE for a different problem (|(3-4x)/7| > 3+2x); describe THIS problem.
Return ONLY valid JSON (no surrounding markdown or prose):
{{
  "entities": {{"x": "real variable"}},
  "formal_model": ["|(3-4x)/7| > 3+2x"],
  "implicit_question": "Find all real x satisfying the absolute value inequality.",
  "approach_candidates": [
    "Step-by-step algebraic case split",
    "Graphical function intersection",
    "Critical point interval test"
  ],
  "formal_claim": {{"kind": "inequality_solution", "domain": "real", "vars": ["x"], "assumptions": [], "objects": {{"inequalities": ["abs((3-4*x)/7) > 3+2*x"], "var": "x"}}}}
}}""",
            expected_output="JSON: formal mathematical specification",
            agent=modeler,
        )

        raw1 = _kickoff(modeler, task1, stage, verbose=False).strip()
        try:
            spec = _parse_json(raw1)
            if not isinstance(spec, dict):
                raise ValueError("the Modeler did not return a JSON object")
        except Exception as e:
            return {}, None, [f"Invalid modeler JSON: {e}"]
        fc = spec.pop("formal_claim", None)
        claim, problems = None, [] if fc is None else ["formal_claim must be an object or null"]
        if isinstance(fc, dict):
            try:
                claim, problems = new_claim(
                    fc.get("kind", ""),
                    fc.get("objects") or {},
                    vars=fc.get("vars") or [],
                    domain=fc.get("domain", "real"),
                    assumptions=fc.get("assumptions") or [],
                    claim_id="pipeline",
                )
            except Exception as e:
                claim, problems = None, [f"{type(e).__name__}: {e}"]
        if fc is not None and claim is None and not problems:
            problems = ["The proposed formal claim could not be constructed."]
        return spec, claim, problems

    print("Stage 1: Modeler — Formalizing mathematical structure...")
    correction = ""
    for attempt in range(min(2, max_tech)):
        state.math_spec, claim, problems = model_problem("modeler" if not attempt else "modeler_revision", correction)
        if not state.math_spec or problems:
            check = {"status": "revise", "feedback": " ".join(problems) or "Missing specification"}
        else:
            check = _check_spec(q, state.math_spec, claim, n_blanks)
        state.spec_reviews.append(check)
        print(f"Specification review: {check['status']} — {check['feedback']}")
        if check["status"] in ("approved", "invalid"):
            break
        correction = (f"Correct the specification and return all fields again. Review: {check['feedback']}\n"
                      f"Previous draft: {json.dumps(dict(state.math_spec, formal_claim=claim))}")
    if check["status"] != "approved":
        # the review advises: an unapproved claim is never used, but the lesson is still generated
        claim = None
        print("Specification not approved. Continuing without a deterministic claim.")
    if claim is not None and not problems:
        state.formal_claim = claim
        print(f"FormalClaim locked: {claim['kind']} (sha256 {claim['claim_hash'][:12]})")
    else:
        state.math_verdict = "unverifiable"
        print("No deterministic claim. Independent mathematical review required.")
    print("Stage 1 complete — Mathematical specification locked.\n")

    print("Stage 2: Architect — Building step-by-step pedagogical scaffold...")
    task2 = Task(
        description=f"""\
Mathematical specification: {json.dumps(state.math_spec, ensure_ascii=False)}
Student: {AUDIENCE}
Problem: '{q}'
{blanks_text}

Plan a lesson for this student. Use the first of the Modeler's approach_candidates unless another is
clearly better. Use 3-5 steps; each is one meaningful move with the rule behind it, routine algebra
grouped inside it; no solve(), desolve(), find_root() or solve_ineq(). Every answer blank comes out of a
step. End with a check of the result.
- lesson_title, 2-4 learning_objectives ("You will be able to ...") and why_it_matters.
- intuition: illustrates only the one key idea, not the whole problem. First "scene": one line naming who,
  where, one everyday object and two real numbers (e.g.
  "Ana walks to a bakery; near means at most 3 steps; she stands 5 steps away"). Then "analogy": that same
  scene told in plain short sentences that the student has lived through. Then "mapping" (story thing =
  math thing) and "limits". Words such as landmark, target, marker, threshold or magnitude do not make a scene.
- visualization: a 2D figure and what to notice in it; for a process, a simulation plotting successive states.
- steps_outline: 3-5 entries, one per meaningful step (one markdown cell and one code cell each).
- summary_points (3-5) and the most common_mistake.

Return ONLY JSON in this format (the example is for a different problem):
{{
  "lesson_title": "Solving absolute value inequalities by splitting into cases",
  "learning_objectives": ["You will be able to split an absolute value into two cases"],
  "why_it_matters": "Absolute values measure distance, so these inequalities describe tolerances.",
  "intuition": {{
    "scene": "Ana, a bakery on her street, near = at most 3 steps, Ana stands 5 steps left or 5 steps right.",
    "analogy": "Ana's bakery is on her street. She counts as near it if she is at most 3 steps away. \
Standing 5 steps to the left or 5 steps to the right, she is 5 steps away both times, so not near.",
    "mapping": "Ana's spot = $x$; steps from the bakery = $|x|$; left or right = the cases $x<0$ and $x \\\\ge 0$.",
    "limits": "Here the 'near enough' distance is not fixed: the right side $3+2x$ changes as Ana walks."
  }},
  "visualization": {{"what": "The V-shaped graph and the line $y = 3+2x$.", "notice": "Solutions are where the V is above the line."}},
  "primary_approach": "Algebraic case split",
  "summary_points": ["Absolute value means distance", "Each case keeps its own condition"],
  "common_mistake": "Forgetting to intersect a case's result with that case's condition.",
  "steps_outline": [{{"step_id": 1, "step_title": "Split into two cases", "math_operation": "A >= 0 and A < 0"}}]
}}""",
        expected_output="JSON: typed pedagogical scaffold",
        agent=architect,
    )

    raw2 = _kickoff(architect, task2, "architect").strip()
    try:
        state.scaffold = _parse_json(raw2)
        if not isinstance(state.scaffold, dict):
            raise ValueError("the Architect did not return a JSON object")
    except Exception as e:
        print(f"Architect parse notice ({e}) — the Cell Writer will design the steps itself.")
        candidates = state.math_spec.get("approach_candidates") or []
        state.scaffold = {
            "primary_approach": candidates[0] if candidates else "Step-by-step solution",
            "why_this_approach": ("Fallback: no scaffold was produced, so design the purpose, analogy, steps, "
                                  "visualization and summary directly from the problem."),
            "steps_outline": [],
        }
    print("Stage 2 complete — Pedagogical scaffold locked.\n")

    tech_feedback = "none, this is the first attempt."
    tech_status   = "technical_approved"
    tech_failed: List[str] = []

    final_answer_rule = "FINAL_ANSWER is built from values computed in earlier cells, never typed in."
    if state.formal_claim:
        final_answer_rule += f" It must be {state.formal_claim['answer_format']}."
    if n_blanks:
        final_answer_rule += (
            f"\nANSWERS is a list of exactly {n_blanks} entries, one per blank in order: computed values, or strings "
            "such as 'A', 'T' or 'NONE' for multiple-choice, true/false or 'none' blanks. A blank that asks to "
            "classify (which kind, how many solutions, increasing or decreasing) takes the category word, "
            "not the computed result. Follow blank_schema exactly, including labels, ordering and lengths. "
            "A symbolic combination of named vectors is an expression, not a coordinate tuple. "
            "Keep FINAL_ANSWER separate when its verifier format differs."
        )

    best: Optional[Dict[str, Any]] = None
    repair_indices = []
    while state.technical_iteration <= max_tech:
        print(f"\nTechnical Iteration {state.technical_iteration}/{max_tech}")
        if repair_indices:
            record = {"iteration": state.technical_iteration, "allowed": repair_indices}
            try:
                record["changed"] = _repair_cells(repair_indices, tech_feedback)
            except (ValueError, TypeError, SyntaxError, KeyError) as exc:
                record["error"] = str(exc)
            print(f"  Cell repair: {record}")
            state.cell_repairs.append(record)
            repair_indices = []
        else:
            previous = ""
            if state.technical_iteration > 1 and os.path.exists(_nb_path()):
                previous = (
                    "\nYour previous notebook, as JSON cells with their outputs:\n" + notebook_json() +
                    "\nRevise it: copy every cell that ran correctly unchanged and change only what the feedback "
                    "names. Leave out the locked cells; they are inserted again automatically.\n"
                )
            if os.path.exists(_nb_path()):
                os.remove(_nb_path())

            task3 = Task(
                description=f"""\
Lesson plan: {json.dumps(state.scaffold, ensure_ascii=False)}
Mathematical specification: {json.dumps(state.math_spec, ensure_ascii=False)}
Student: {AUDIENCE}
Problem: '{q}'
{blanks_text}
Feedback on the previous attempt: {tech_feedback}
{previous}
{SAGEMATH_RULES}
Write the notebook as a JSON array of cells, each with "cell_type", "role" and "source", in a warm
tutor voice in English. All mathematics in markdown and in labels is LaTeX ($...$ or $$...$$). Order:
1. "purpose" markdown: "# <title>", "## What you will learn" (the objectives) and why it matters.
   The problem statement and a setup cell defining show_step are inserted after it automatically.
2. "intuition" markdown: "## The big idea": tell the lesson plan's scene as a short story with its people,
   objects and numbers, then its mapping to the math and its limits.
3. "approach" markdown: the plan and why it fits, with a table Step | What we do | In math, one row
   per step.
4. Per step (3-5 steps): a "step" markdown cell (at most 2 short sentences: what we do and why; recall the
   story only where the key idea is used) and a "step" code cell with that one move, routine algebra grouped
   inside it, at most 8 lines, ending with show_step. The code computes each line of the move with Sage and
   passes those lines to one show_step, so the output shows the derivation top to bottom.
5. "visualization": markdown on what to look for, code that draws the problem itself with the answer point
   or region marked and labelled and calls .show(), and markdown on what it shows (refer to curves by their
   colors or legend labels).
6. The last code cell ("step") defines FINAL_ANSWER{' and ANSWERS' if n_blanks else ''}.
7. "summary" markdown, the last cell: "## Summary" with the answer to every part, "### What you learned"
   and "### Watch out for".
{final_answer_rule}
Save the notebook by calling NotebookWriterTool with the JSON array.

Format (sources shortened):
[
  {{"cell_type": "markdown", "role": "purpose", "source": "# ...\\n\\n## What you will learn\\n- You will be able to ..."}},
  {{"cell_type": "markdown", "role": "intuition", "source": "## The big idea\\n\\n..."}},
  {{"cell_type": "markdown", "role": "approach", "source": "## Our plan\\n\\n...\\n\\n| Step | What we do | In math |\\n|---|---|---|\\n| 1 | ... | $...$ |"}},
  {{"cell_type": "markdown", "role": "step", "source": "### Step 1: ..."}},
  {{"cell_type": "code", "role": "step", "source": "var('x')\\nlhs = ...\\nshow_step(r\\"Left side $L(x)$\\", lhs)"}},
  {{"cell_type": "markdown", "role": "visualization", "source": "### Seeing it\\n\\nIn the graph below, look for ..."}},
  {{"cell_type": "code", "role": "visualization", "source": "g = plot(..., legend_label='...') + plot(...)\\ng.show()"}},
  {{"cell_type": "markdown", "role": "visualization", "source": "The graph shows ..."}},
  {{"cell_type": "code", "role": "step", "source": "FINAL_ANSWER = ...\\nshow_step(r\\"Final answer\\", FINAL_ANSWER)"}},
  {{"cell_type": "markdown", "role": "summary", "source": "## Summary\\n\\n...\\n\\n### What you learned\\n- ...\\n\\n### Watch out for\\n..."}}
]""",
                expected_output="Confirmation that the notebook was saved.",
                agent=cell_writer,
            )
            crew3_out = _kickoff(cell_writer, task3, "cell_writer")

            if not os.path.exists(_nb_path()):
                print("  Notebook file not found on disk — extracting from kickoff response...")
                notebook_writer_tool.run(cells_json_str=crew3_out)

        notebook_written = os.path.exists(_nb_path())
        banned_calls = []
        structure_problems: List[str] = []
        if notebook_written:
            cleanup_report = deterministic_notebook_cleanup()
            print(f"  {cleanup_report}")
            banned_calls = detect_banned_functions()
            sage_start = time.perf_counter()
            # Read before the threads start: embedding rewrites the file and nbformat.write is not atomic.
            code = notebook_code(_nb_path())
            with ThreadPoolExecutor(max_workers=3) as pool:
                embed_job = pool.submit(embed_notebook_outputs)
                answers_job = pool.submit(capture_answers, code=code) if n_blanks else None
                verify_job = (pool.submit(verify, state.formal_claim, code, runner=select_runner())
                              if state.formal_claim else None)
            embed_report = embed_job.result()
            captured = answers_job.result() if answers_job else None
            math_result = verify_job.result() if verify_job else None
            _add_time("sagecell", sage_start)
            print(f"  {embed_report.splitlines()[0]}")
            with open(_nb_path(), "r", encoding="utf-8") as f:
                structure_problems = check_structure(nbformat.read(f, as_version=4),
                                                     outputs_embedded=embed_report.startswith("SUCCESS"))
            if not embed_report.startswith("SUCCESS") and "notebook_did_not_run" not in structure_problems:
                structure_problems.append("notebook_did_not_run")
            print(f"  Lesson structure: {', '.join(structure_problems) or 'complete'}")
        else:
            print("  No notebook was written in this iteration — skipping verification and technical review.")

        answers_problem = None
        if notebook_written and n_blanks:
            state.answers, state.answers_error = captured["answers"], captured["error"]
            if state.answers is not None and not state.answers_error:
                issues = validate_answers(state.math_spec["blank_schema"], state.answers)
                state.answers_error = "; ".join(issues) or None
            answers_problem = state.answers_error
            print(f"  ANSWERS: {state.answers!r}" + (f" — {answers_problem}" if answers_problem else ""))

        math_verdict = None
        if notebook_written and state.formal_claim:
            print("  Verifying FINAL_ANSWER against the Modeler's FormalClaim...")
            math_verdict = math_result
            state.math_verdict = math_verdict.status
            state.math_p_correct = math_verdict.p_correct
            failed = [f"T{e.tier} {e.checker} {e.property}: {e.detail}" for e in math_verdict.evidence if e.verdict == "fail"]
            p_text = f" (p={math_verdict.p_correct:.4f})" if math_verdict.p_correct is not None else ""
            print(f"  Math verification: {state.math_verdict}{p_text}" + (f" — {'; '.join(failed)}" if failed else ""))
            if state.math_verdict == "claim_tampered":
                print("  FormalClaim changed after Stage 1 — verification disabled for this run.")
                state.formal_claim = None

        run_status = "not run"
        if notebook_written:
            if embed_report.startswith("SUCCESS"):
                run_status = "the notebook ran to the end" + (f", but {answers_problem}" if answers_problem else "")
            else:
                run_status = answers_problem or re.sub(r"\x1b\[[0-9;]*m", "", embed_report)[-600:]
        if notebook_written and embed_report.startswith("FAILED") and state.technical_iteration < max_tech:
            nb = nbformat.read(_nb_path(), as_version=4)
            try:
                report = diagnose(nb, _execute_sagemath)
            except (RuntimeError, ValueError) as exc:
                report = {"errors": [], "failure": str(exc)}
            state.cell_diagnostics.append(dict(report, iteration=state.technical_iteration))
            repair_indices = [e["cell"] for e in report["errors"] if not _is_locked(nb.cells[e["cell"]])]
            if repair_indices:
                run_status += "\nIsolated cell errors (later errors may be consequences): " + json.dumps(report["errors"])
        task4 = Task(
            description=f"""\
Technical review of the SageMath notebook: its code and displayed outputs.
The pipeline already ran it: {run_status}.
Banned calls found by the pipeline: {banned_calls or 'none'}.

The notebook as JSON cells (code cells carry their displayed outputs, [figure] = a plot):
{notebook_json()}

• If the run failed, find the failing line and give the exact fix. You may test a fix with SageMathREPLTool.
• Sage's * and / never reverse an inequality for a negative factor; the notebook uses scale(rel, c) from its
  setup cell, which does. Check every sign flip by hand, and never conclude from a REPL result that used * or /
  on an inequality.
• To solve a relation linear in x, recommend lines = isolate(rel, x) from the setup cell (every line, x on the
  left, sign handled; bound = lines[-1].rhs()), not hand-typed numbers or * and /. Build sets with
  RealSet(lines[-1]), not a hand-picked constructor.
• Otherwise check that every displayed result is mathematically correct.
status is "technical_approved" if the notebook ran and every displayed code result is correct, even when the
prose has errors; otherwise "needs_technical_revision" with line-level revision_instructions for code and
outputs only. Errors only in markdown cells (wrong numbers, claims or descriptions) go in prose_fixes: give
the cell index and the corrected sentence.

Return ONLY JSON:
{{"status": "technical_approved | needs_technical_revision", "execution_output": "...", "revision_instructions": "... or null", "prose_fixes": "... or null"}}""",
            expected_output="JSON: technical QA status",
            agent=evaluator,
        )

        if notebook_written:
            raw4 = _kickoff(evaluator, task4, "evaluator").strip()
            try:
                eval4     = _parse_json(raw4)
                llm_tech  = str(eval4.get("status", "")) if isinstance(eval4, dict) else "unparseable"
                if not isinstance(eval4, dict):
                    eval4 = {}
            except Exception:
                llm_tech = "unparseable"
                eval4 = {}
        else:
            llm_tech, eval4 = "skipped", {}
        prose_fixes = prose_fixes_of(eval4)

        math_status = math_verdict.status if math_verdict is not None else None
        if notebook_written and should_review_claim(math_status, embed_report.startswith("SUCCESS"), answers_problem,
                                                    llm_tech, bool(state.claim_revisions)):
            # The Modeler sees the problem and its old claim, never the notebook, so the claim stays independent of the answer.
            print("  Math verdict 'incorrect' on an approved notebook — asking the Modeler to re-check its claim...")
            review = ("A previous formalisation is shown below. Re-read the problem and check whether it formalises "
                      "exactly the quantity the problem asks for (all blanks / the asked form). If it is wrong, return "
                      "a corrected claim; if it is right, return it unchanged.\n"
                      f"Previous formal_claim: {json.dumps({k: v for k, v in state.formal_claim.items() if k != 'claim_hash'}, ensure_ascii=False)}\n")
            _, new, review_problems = model_problem("modeler_review", review)
            old_hash = state.formal_claim["claim_hash"]
            revision = {"iteration": state.technical_iteration, "old_hash": old_hash,
                        "new_hash": new["claim_hash"] if new is not None else None, "changed": False,
                        "verdict_before": math_status, "verdict_after": math_status}
            changed = new is not None and not review_problems and new["claim_hash"] != old_hash
            if changed:
                check = _check_spec(q, state.math_spec, new, n_blanks)
                state.spec_reviews.append(check)
                changed = check["status"] == "approved"
            if changed:
                best = None
                revision["changed"] = True
                final_answer_rule = final_answer_rule.replace(state.formal_claim["answer_format"], new["answer_format"])
                state.formal_claim = new
                print(f"  FormalClaim revised (sha256 {new['claim_hash'][:12]}); verifying again...")
                math_verdict = verify(new, code, runner=select_runner())
                state.math_verdict, state.math_p_correct = math_verdict.status, math_verdict.p_correct
                math_status = revision["verdict_after"] = math_verdict.status
                print(f"  Math verification after the claim review: {math_status}")
            else:
                print("  The Modeler kept its claim"
                      + (f" ({'; '.join(review_problems)})" if review_problems and new is None else "") + ".")
            state.claim_revisions.append(revision)
        math_check = None
        if (notebook_written and embed_report.startswith("SUCCESS") and not answers_problem
                and (math_status in (None, "unverifiable", "claim_tampered", "format_error") or
                     (n_blanks > 1 and math_status == "verified"))):
            for _ in range(2):  # an unreadable reply is an infrastructure failure: ask once more
                math_check = review_math(q, state.answers, code,
                                         lambda prompt: _independent_call("math_review", "Mathematical Reviewer", prompt))
                if math_check["status"] != "invalid":
                    break
            state.math_reviews.append(dict(math_check, iteration=state.technical_iteration))
            print(f"  Independent math review: {math_check['status']} - {math_check['feedback']}")
        tech_status, tech_failed = decide_technical_status(
            llm_tech, banned_calls, math_status, state.technical_iteration, max_tech, notebook_written,
            answers_problem, structure_problems, math_check["status"] if math_check else None)

        if notebook_written:
            rank = iteration_rank(embed_report.startswith("SUCCESS"), answers_problem, math_status, len(tech_failed))
            if best is None or rank >= best["rank"]:
                with open(_nb_path(), "rb") as f:
                    best = {"rank": rank, "iteration": state.technical_iteration, "notebook": f.read(),
                            "answers": state.answers, "answers_error": state.answers_error,
                            "math_verdict": state.math_verdict, "math_p_correct": state.math_p_correct,
                            "tech_failed": tech_failed}

        if tech_status == "technical_approved":
            print(f"Technical loop cleared — {tech_status} (iteration {state.technical_iteration})")
            break

        parts = []
        if repair_indices:
            parts.append(run_status)
        if math_check and math_check["status"] != "approved":
            parts.append("Independent math review: " + math_check["feedback"])
        if not notebook_written:
            parts.append("No notebook was saved. You must call NotebookWriterTool with the complete JSON array "
                         "of cells; describing the notebook in your reply is not enough.")
        if llm_tech not in ("technical_approved", "unparseable") and eval4.get("revision_instructions"):
            parts.append(str(eval4["revision_instructions"]))
        if prose_fixes:
            parts.append(f"Correct these factual errors in the text: {prose_fixes}")
        if llm_tech == "unparseable":
            parts.append("The technical review could not be read; make sure every code cell runs and shows each step.")
        if banned_calls:
            parts.append(
                f"Banned calls detected in cells: {banned_calls}. Replace solver calls with step-by-step algebra, "
                "and write fractions as QQ(a)/b, never Rational(a, b) (its second argument is a number base in Sage)."
            )
            method_names = [c.split("()")[0] for v in banned_calls for c in v["banned_calls"] if "as a function" in c]
            if method_names:
                parts.append(method_call_feedback(method_names))
        if math_status in MATH_FAILURES and math_verdict.revision_instruction:
            parts.append(math_verdict.revision_instruction)
            if math_status == "format_error" and n_blanks:
                parts.append(FORMAT_SCOPE)
        if answers_problem:
            parts.append(
                f"{answers_problem}. The last code cell must define ANSWERS as a list with exactly {n_blanks} "
                "entries, one per answer blank in order, and every code cell must run without errors."
            )
        parts += [STRUCTURE_FEEDBACK[p] for p in structure_problems if p in STRUCTURE_FEEDBACK]
        if "output_not_latex" in structure_problems:
            with open(_nb_path(), "r", encoding="utf-8") as f:
                flagged = output_plain_math(nbformat.read(f, as_version=4))
            parts.append("Plain-text math in the outputs: " + ", ".join(repr(s) for s in flagged) + ".")
        if "output_verbatim" in structure_problems:
            with open(_nb_path(), "r", encoding="utf-8") as f:
                flagged = output_verbatim(nbformat.read(f, as_version=4))
            parts.append("Typewriter text in the outputs: " + ", ".join(repr(s) for s in flagged) + ".")

        if tech_status == "rejected":
            if best is not None and best["iteration"] != state.technical_iteration:
                with open(_nb_path(), "wb") as f:
                    f.write(best["notebook"])
                state.answers, state.answers_error = best["answers"], best["answers_error"]
                state.math_verdict, state.math_p_correct = best["math_verdict"], best["math_p_correct"]
                tech_failed = best["tech_failed"]
                print(f"Restored iteration {best['iteration']}, the best attempt (the last one was worse).")
            print(f"Technical loop exhausted — rejected; still failing: {', '.join(tech_failed)}")
            break

        print(f"Technical revision requested ({', '.join(tech_failed)}). Routing back to Cell Writer...")
        tech_feedback = " ".join(parts) or "Ensure code runs without error and avoids solve()."
        state.technical_iteration += 1

    if tech_status == "rejected":
        print("Stopping: the notebook failed the technical checks, so the pedagogical stage is skipped.")
        _add_time("total", run_start)
        print_summary(state, tech_status, tech_failed, "skipped", [], outputs_embedded=False)
        return build_result(state, tech_status, tech_failed, "skipped", [], n_blanks)

    ped_feedback = f"Correct these factual errors in the text: {prose_fixes}" if prose_fixes else ""
    ped_status   = "approved" if max_ped else "skipped"
    ped_failed_dims: List[str] = []

    if state.formal_claim:
        stated_answer_rule = (
            "Also copy the final answer the summary states (even if you think it is wrong) into stated_final_answer "
            f"as one line of SageMath: {state.formal_claim['answer_format']}. Use null if it states none.\n"
        )
        stated_answer_field = ',\n  "stated_final_answer": "<single-line SageMath expression or null>"'
    else:
        stated_answer_rule, stated_answer_field = "", ""

    while state.pedagogical_iteration <= max_ped:
        print(f"\nPedagogical Iteration {state.pedagogical_iteration}/{max_ped}")

        if state.pedagogical_iteration == 1:
            figure_start = time.perf_counter()
            with open(_nb_path(), "r", encoding="utf-8") as f:
                state.figure_check = check_figures(nbformat.read(f, as_version=4))
            _add_time("figure_check", figure_start)
            for field, value in state.figure_check["usage"].items():
                _RUN["usage"][field] = _RUN["usage"].get(field, 0) + value
            print(f"  Figure check: {state.figure_check['status']}"
                  + (f" — {state.figure_check['error']}" if state.figure_check["status"] == "error" else ""))
            if state.figure_check["status"] == "inconsistent":
                ped_feedback = (f"{ped_feedback} Fix the text about the figure so it matches the plot: "
                                + "; ".join(state.figure_check["issues"])).strip()

        if ped_feedback:
            task3b = Task(
                description=f"""\
Fix these problems in the lesson text: {ped_feedback}
Student: {AUDIENCE}

The notebook as JSON cells (code cells carry their displayed outputs, [figure] = a plot):
{notebook_json()}

Rewrite only the markdown cells that need it with
NotebookMarkdownUpdaterTool: [{{"index": <cell_index>, "source": "<revised markdown>"}}].
Code, outputs and the locked problem statement cannot change, and cells cannot be added or removed,
so keep each cell's role. Keep numbers and formulas consistent with the code outputs.

{LESSON_STANDARDS}""",
                expected_output="Confirmation of markdown narrative update.",
                agent=narrative_reviser,
            )
            _kickoff(narrative_reviser, task3b, "narrative_reviser")
            deterministic_notebook_cleanup()

        task5 = Task(
            description=f"""\
The notebook as JSON cells (code cells carry their displayed outputs, [figure] = a plot):
{notebook_json()}

Score the lesson text (markdown cells; code outputs are context). Each dimension is true or false:
1. implicit_question_answered: the summary states the answer to every part of '{q}'.
2. tone_match: the tone is clear, friendly and easy to understand.
3. language_consistency: the text is consistently in English.
4. level_appropriateness: suitable for a university student, in 3-5 meaningful steps with routine algebra grouped.
5. no_meta_commentary: no AI or prompt talk.
6. purpose_stated: before the problem, a purpose, checkable objectives and why it matters.
7. intuition_built: a concrete daily-life scene with real objects and numbers that a university student knows,
   in plain words, mapped to the math, limits stated, not misleading, explains the one key idea only; false
   if it is forced to model every part of the problem, if the scene is abstract (e.g. 'magnitude',
   'threshold', 'marker') or if it is no easier to picture than the math itself. A closing line on what the
   story does not cover is expected, not a flaw.
8. visualization_explained: every figure is introduced and interpreted, matching what the code draws.
9. summary_recaps_learning: the last cell recaps the ideas learned and a common mistake, not only the answer.

LaTeX notation and the correctness of the answer are checked automatically; do not judge them.
If any dimension is false, status is "needs_narrative_revision" and revision_instructions give, per
failing dimension, the cell index and the exact change. Otherwise status is "approved".
{stated_answer_rule}
Return ONLY JSON:
{{
  "status": "approved | needs_narrative_revision",
  "dimension_scores": {{
{chr(10).join(f'    "{d}": true,' for d in PED_DIMENSIONS)[:-1]}
  }},
  "revision_instructions": "... or null"{stated_answer_field}
}}""",
            expected_output="JSON: pedagogical validation assessment",
            agent=validator,
        )

        raw5 = _kickoff(validator, task5, "validator").strip()
        try:
            eval5      = _parse_json(raw5)
            ped_status = str(eval5.get("status", "")) if isinstance(eval5, dict) else "unparseable"
            if not isinstance(eval5, dict):
                eval5 = {}
        except Exception:
            ped_status = "unparseable"
            eval5 = {}

        answer_check = {"status": "unchecked", "stated": None, "detail": "no FormalClaim"}
        if state.formal_claim:
            print("  Checking the final answer stated in the conclusion...")
            answer_check = check_stated_answer(state.formal_claim, eval5.get("stated_final_answer"))
            print(f"  Stated answer {answer_check['stated']!r}: {answer_check['status']}")
        state.stated_answer = answer_check["stated"]
        state.stated_answer_check = answer_check["status"]

        with open(_nb_path(), "r", encoding="utf-8") as f:
            notation = notation_issues(nbformat.read(f, as_version=4))
        state.notation_issues = notation
        print(f"  LaTeX notation: {'ok' if not notation else f'plain-text math in {len(notation)} cell(s)'}")

        ped_status, ped_failed_dims = decide_pedagogical_status(
            eval5, ped_status, state.pedagogical_iteration, max_ped, answer_check["status"], not notation)

        if ped_status == "rejected":
            print(f"Pedagogical loop exhausted — rejected; still failing: {', '.join(ped_failed_dims)}")
            break

        if ped_status in ("approved", "approved_with_warnings"):
            print(f"Pedagogical loop cleared — {ped_status} (iteration {state.pedagogical_iteration})")
            break

        print(f"Narrative revision requested. Routing to Narrative Reviser...")
        ped_feedback = eval5.get("revision_instructions") or "Refine explanations for clarity and tone."
        if answer_check["status"] not in ANSWER_CHECK_PASS:
            ped_feedback = f"{ped_feedback} {stated_answer_feedback(answer_check)}"
        if notation:
            ped_feedback = f"{ped_feedback} {notation_feedback(notation)}"
        state.pedagogical_iteration += 1

    _add_time("total", run_start)
    print_summary(state, tech_status, [], ped_status, ped_failed_dims, outputs_embedded=True)
    return build_result(state, tech_status, [], ped_status, ped_failed_dims, n_blanks)


def build_result(state, tech_status: str, tech_failed: List[str], ped_status: str, ped_failed: List[str],
                 n_blanks: int) -> Dict[str, Any]:
    spec = state.math_spec if isinstance(state.math_spec, dict) else {}
    scaffold = state.scaffold if isinstance(state.scaffold, dict) else {}
    return {
        "model": OPENAI_MODEL.removeprefix("openai/"),
        "question": _RUN["question"],
        "notebook_path": _RUN["notebook_path"],
        "approach_candidates": spec.get("approach_candidates") or [],
        "primary_approach": scaffold.get("primary_approach"),
        "formal_claim": state.formal_claim,
        "math_verdict": state.math_verdict,
        "math_p_correct": state.math_p_correct,
        "stated_answer": state.stated_answer,
        "stated_answer_check": state.stated_answer_check,
        "n_blanks": n_blanks,
        "answers": state.answers,
        "answers_error": state.answers_error if n_blanks else None,
        "technical_status": tech_status,
        "technical_failed": tech_failed,
        "technical_iterations": state.technical_iteration,
        "pedagogical_status": ped_status,
        "pedagogical_failed": ped_failed,
        "pedagogical_iterations": state.pedagogical_iteration if ped_status != "skipped" else 0,
        "notation_issues": state.notation_issues,
        "claim_revisions": state.claim_revisions,
        "spec_reviews": state.spec_reviews,
        "math_reviews": state.math_reviews,
        "cell_diagnostics": state.cell_diagnostics,
        "cell_repairs": state.cell_repairs,
        "figure_check": state.figure_check,
        "usage": dict(_RUN["usage"]),
        "timings": dict(_RUN["timings"]),
        "math_spec": spec,
        "scaffold": scaffold,
    }


def print_summary(state, tech_status: str, tech_failed: List[str], ped_status: str, ped_failed: List[str],
                  outputs_embedded: bool) -> None:
    stopped = tech_status == "rejected"
    print(f"\n{'=' * 60}")
    print("  MAS PIPELINE STOPPED (rejected)" if stopped else "  MAS PIPELINE COMPLETE (v4 Step-by-Step Architecture)")
    tech_text = f" (failing: {', '.join(tech_failed)})" if tech_failed else ""
    print(f"  Technical Status       : {tech_status}{tech_text}")
    p_text = f" (p={state.math_p_correct:.4f})" if state.math_p_correct is not None else ""
    print(f"  Math Verification      : {state.math_verdict}{p_text}")
    stated_text = f" ({state.stated_answer})" if state.stated_answer else ""
    print(f"  Stated Answer Check    : {state.stated_answer_check}{stated_text}")
    ped_text = f" (failing: {', '.join(ped_failed)})" if ped_failed else ""
    print(f"  Pedagogical Status     : {ped_status}{ped_text}")
    print(f"  Technical Iterations   : {state.technical_iteration}")
    print(f"  Pedagogical Iterations : {state.pedagogical_iteration if ped_status != 'skipped' else 0}")
    print(f"  Answers                : {state.answers!r}" + (f" ({state.answers_error})" if state.answers_error and state.answers_error != "not_run" else ""))
    usage = _RUN["usage"]
    print(f"  Tokens                 : {usage.get('prompt_tokens', 0)} prompt, {usage.get('completion_tokens', 0)} completion")
    print(f"  Timings (s)            : {', '.join(f'{k} {v}' for k, v in _RUN['timings'].items())}")
    print(f"  Output Notebook        : {_RUN['notebook_path']}")
    print("                           (with pre-computed outputs embedded)" if outputs_embedded
          else "                           (as last written; outputs not embedded)")
    print(f"{'=' * 60}\n")


if __name__ == "__main__":
    run_pipeline()
