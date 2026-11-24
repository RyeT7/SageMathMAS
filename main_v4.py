import ast
import os
import re
import json
import uuid
from typing import Optional, List, Dict, Any

from dotenv import load_dotenv
from sagecell_client import run_sagecell, select_runner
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

USER_PROFILE = {
    "question":     "determine x from |(3-4x)/7| > 3+2x",
    "education":    "High School",
    "style":        "Casual & easy to understand",
    "language":     "English",
    "detail_level": "Detailed",
}

SAGEMATH_RULES = """\
STRICT SAGEMATH SYNTAX & PEDAGOGY RULES:

1. ABSOLUTELY NO BLACK-BOX SOLVERS:
   • DO NOT use solve(), desolve(), find_root(), or solve_ineq().
   • The tutorial MUST teach procedural mathematics by showing each algebraic
     step clearly so the student learns how to solve by hand using computation.

2. PREFERRED OPERATIONS (show every intermediate result):
   • Prefer elementary operations that expose each step (listed below).
   • diff(), integrate(), limit(), sum(), series and matrix methods are allowed when the
     problem needs them, but print the expression before and after each such call and
     explain the rule being applied; never jump straight to the final answer.
   • var('x')                          — declare every symbolic variable first
   • expr.expand()                     — expand algebraic products and powers
   • expr.collect(x)                   — collect terms by variable x
   • expr.coefficient(x, 1)            — extract coefficient of x
   • expr.subs(x=value)               — substitute numerical/symbolic value
   • bool(lhs > rhs)                   — verify inequality numerically
   • QQ(a)/b                           — exact rational fraction a/b (e.g. QQ(3)/4 is 3/4)
     NEVER write Rational(a, b): in Sage the second argument is a number base,
     so Rational(3, 4) is 3, not 3/4.
   • show(expr) or print(label, expr)  — print every intermediate step clearly

3. ONLY WHEN THE PROBLEM IS AN ABSOLUTE VALUE INEQUALITY (|A| > B), use this workflow:
   • Step A: Clear positive denominators by multiplying both sides.
   • Step B: Case 1: Assume inner expression A >= 0.
             Replace |A| with A. Solve inequality by:
             1. Subtracting terms to collect x on LHS.
             2. Dividing by coefficient (if negative, reverse inequality!).
             3. Intersecting the result with the Case 1 domain condition (A >= 0).
   • Step C: Case 2: Assume inner expression A < 0.
             Replace |A| with -A. Solve inequality by:
             1. Expanding and moving terms.
             2. Dividing by coefficient (reversing sign if negative).
             3. Intersecting with the Case 2 domain condition (A < 0).
                CRITICAL: If the intersection is empty, explicitly explain that
                Case 2 yields NO valid solutions!
   • Step D: Union the valid solution sets from both cases.
   • Step E: Verify test values inside and outside the solution set with bool().
"""


def _parse_json(raw: str) -> dict:
    text = str(raw).strip()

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
    "level_appropriateness", "detail_level_match", "no_meta_commentary",
)

ANSWER_CHECK_PASS = ("verified", "unverifiable", "unchecked")


def decide_pedagogical_status(evaluation: Dict[str, Any], llm_status: str, iteration: int, max_iter: int,
                              answer_check: str = "unchecked"):
    scores = evaluation.get("dimension_scores")
    if isinstance(scores, dict) and scores:
        failed = [d for d in PED_DIMENSIONS if scores.get(d) is not True]
    elif llm_status == "unparseable":
        failed = ["validator_output_unparseable"]
    else:
        failed = ["dimension_scores_missing"]
    if answer_check not in ANSWER_CHECK_PASS:
        failed.append(f"conclusion_matches_answer ({answer_check})")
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
        return ("The conclusion cell does not state the final answer. State it explicitly, "
                "taken from the result printed by the FINAL_ANSWER code cell.")
    if check["status"] == "incorrect":
        return (f"The conclusion cell states the final answer as {check['stated']}, which the verifier found to be "
                "incorrect. Rewrite the conclusion so it states exactly the result printed by the FINAL_ANSWER "
                "code cell, and make the step explanations agree with the code outputs.")
    return (f"The final answer stated in the conclusion could not be read ({check['stated']!r}). State the final "
            "answer explicitly and unambiguously, exactly as printed by the FINAL_ANSWER code cell.")


MATH_FAILURES = ("incorrect", "format_error", "execution_error")


def decide_technical_status(llm_status: str, banned_calls: List[Dict[str, Any]], math_status: Optional[str],
                            iteration: int, max_iter: int, notebook_written: bool = True,
                            answers_problem: Optional[str] = None):
    if not notebook_written:
        return ("rejected" if iteration >= max_iter else "needs_technical_revision"), ["notebook_not_written"]
    failed = []
    if answers_problem:
        failed.append(f"answers: {answers_problem}")
    if banned_calls:
        failed.append("banned_calls")
    if math_status in MATH_FAILURES:
        failed.append(f"verifier: {math_status}")
    if llm_status == "unparseable":
        failed.append("evaluator_output_unparseable")
    elif llm_status != "technical_approved":
        failed.append(f"evaluator: {llm_status or 'status_missing'}")
    if not failed:
        return "technical_approved", []
    return ("rejected" if iteration >= max_iter else "needs_technical_revision"), failed


LOCK_KEY = "mas_locked"
PROBLEM_STATEMENT_LOCK = "problem_statement"
DEFAULT_NOTEBOOK = "output_tutorial.ipynb"
_RUN: Dict[str, Any] = {"question": USER_PROFILE["question"], "notebook_path": DEFAULT_NOTEBOOK, "usage": {}}

USAGE_FIELDS = ("prompt_tokens", "cached_prompt_tokens", "completion_tokens", "reasoning_tokens",
                "total_tokens", "successful_requests")


def _nb_path(path: Optional[str] = None) -> str:
    return path or _RUN["notebook_path"]


def _llm_usage(agent) -> Dict[str, int]:
    getter = getattr(getattr(agent, "llm", None), "get_token_usage_summary", None)
    usage = getter() if callable(getter) else None
    return {f: int(getattr(usage, f, 0) or 0) for f in USAGE_FIELDS}


def _kickoff(agent, task, verbose: bool = True) -> str:
    before = _llm_usage(agent)
    out = Crew(agents=[agent], tasks=[task], verbose=verbose).kickoff()
    after = _llm_usage(agent)
    for f in USAGE_FIELDS:
        _RUN["usage"][f] = _RUN["usage"].get(f, 0) + max(after[f] - before[f], 0)
    return str(out)


def problem_statement_markdown(question: str) -> str:
    counter = iter(range(1, 100000))
    body = re.sub(r"\[ANS\]", lambda _: f"**({next(counter)})** \\_\\_\\_", question.strip())
    return f"# Problem\n\n{body}"


def problem_statement_cell(question: str):
    cell = new_markdown_cell(problem_statement_markdown(question))
    cell.metadata[LOCK_KEY] = PROBLEM_STATEMENT_LOCK
    return cell


def _is_locked(cell) -> bool:
    return bool(cell.get("metadata", {}).get(LOCK_KEY))


def enforce_problem_statement(nb, question: str) -> List[str]:
    changes = []
    expected = problem_statement_markdown(question)
    first = nb.cells[0] if nb.cells else None
    others = [c for c in nb.cells[1:] if not _is_locked(c)]
    if len(others) != len(nb.cells) - 1:
        changes.append("removed a duplicate problem statement cell")
    if first is None or not _is_locked(first):
        if first is not None and first.cell_type == "markdown" and first.source.lstrip().startswith("# "):
            changes.append("replaced the agent's own title cell with the fixed problem statement")
        else:
            if first is not None:
                others.insert(0, first)
            changes.append("inserted the fixed problem statement as cell 0")
        nb.cells = [problem_statement_cell(question)] + others
    elif first.source != expected or first.cell_type != "markdown":
        nb.cells = [problem_statement_cell(question)] + others
        changes.append("restored the fixed problem statement in cell 0")
    else:
        nb.cells = [first] + others
    return changes


def detect_banned_functions(notebook_path: Optional[str] = None) -> List[Dict[str, Any]]:
    notebook_path = _nb_path(notebook_path)
    if not os.path.exists(notebook_path):
        return []

    with open(notebook_path, "r", encoding="utf-8") as f:
        nb = nbformat.read(f, as_version=4)

    violations = []
    banned_pattern = re.compile(r"\b(solve|desolve|find_root|solve_ineq)\s*\(")
    rational_base_pattern = re.compile(r"\bRational\s*\(\s*[^(),]+,\s*[^()]+\)")
    for i, cell in enumerate(nb.cells):
        if cell.cell_type == "code":
            matches = banned_pattern.findall(cell.source)
            matches += ["Rational(a, b)"] * len(rational_base_pattern.findall(cell.source))
            if matches:
                violations.append({
                    "cell_index": i,
                    "banned_calls": matches,
                    "snippet": cell.source[:120],
                })
    return violations


MAX_REPL_RETRIES     = 2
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
    for i, cell in enumerate(nb.cells):
        src = cell.source

        if cell.cell_type == "code":
            cleaned = re.sub(r"^```(?:python|sage|json)?\n?", "", src, flags=re.MULTILINE)
            cleaned = re.sub(r"\n?```$", "", cleaned, flags=re.MULTILINE).strip()
            if cleaned != src:
                cell.source = cleaned
                changes.append(f"Cell {i}: stripped code fences")

        if cell.cell_type == "markdown":
            cleaned = cell.source.replace("\\\\n", "\n").replace("\\n", "\n")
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

    changes += enforce_problem_statement(nb, _RUN["question"])

    with open(notebook_path, "w", encoding="utf-8") as f:
        nbformat.write(nb, f)

    return f"MIDDLEWARE: {len(changes)} fix(es) applied." if changes else "MIDDLEWARE: Notebook clean."


def capture_answers(notebook_path: Optional[str] = None) -> Dict[str, Any]:
    marker = f"__MAS_ANSWERS_{uuid.uuid4().hex[:12]}__"
    probe = (
        "\ntry:\n"
        "    _mas_answers = [str(_a) for _a in ANSWERS] if isinstance(ANSWERS, (list, tuple)) else 'not_a_list'\n"
        "except NameError:\n"
        "    _mas_answers = 'undefined'\n"
        f"print('{marker}' + repr(_mas_answers))\n"
    )
    result = _execute_sagemath(notebook_code(_nb_path(notebook_path)) + probe)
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

    result = _execute_sagemath(script)
    if result.startswith("FAILED"):
        return f"Output embedding skipped due to REPL failure:\n{result}"

    raw_out  = result.replace("SUCCESS:\n", "").replace("SUCCESS:", "").strip()
    segments = raw_out.split(BOUNDARY)

    embedded = 0
    for j, cell_idx in enumerate(code_indices):
        cell_out = segments[j].strip() if j < len(segments) else ""
        nb.cells[cell_idx].execution_count = j + 1
        if cell_out:
            nb.cells[cell_idx].outputs = [
                new_output(
                    output_type="stream",
                    name="stdout",
                    text=cell_out + "\n",
                )
            ]
            embedded += 1
        else:
            nb.cells[cell_idx].outputs = []

    with open(notebook_path, "w", encoding="utf-8") as f:
        nbformat.write(nb, f)

    return f"SUCCESS: Embedded outputs in {embedded}/{len(code_indices)} code cells."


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
            if c_type == "markdown":
                nb.cells.append(new_markdown_cell(src))
            elif c_type == "code":
                nb.cells.append(new_code_cell(src))

        changes = enforce_problem_statement(nb, _RUN["question"])

        with open(_nb_path(), "w", encoding="utf-8") as f:
            nbformat.write(nb, f)
        note = f" Note: {'; '.join(changes)}." if changes else ""
        return "SUCCESS: notebook saved successfully. Cell 0 is the fixed problem statement." + note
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
                cell.source = update_map[i]
                changed += 1

        with open(_nb_path(), "w", encoding="utf-8") as f:
            nbformat.write(nb, f)

        note = (f" Cell(s) {refused} are the fixed problem statement and cannot be edited; "
                "explain or restate the problem in a later cell instead.") if refused else ""
        return f"SUCCESS: Updated {changed} markdown cell(s). Code cells and outputs preserved." + note
    except Exception as e:
        return f"ERROR updating markdown: {e}"


@tool("NotebookReaderTool")
def notebook_reader_tool() -> str:
    """
    Reads the tutorial notebook and returns all cells as structured JSON:
    [{"index": 0, "type": "markdown", "source": "..."}, ...]
    """
    try:
        if not os.path.exists(_nb_path()):
            return "ERROR: the tutorial notebook does not exist."
        with open(_nb_path(), "r", encoding="utf-8") as f:
            nb = nbformat.read(f, as_version=4)
        return json.dumps(
            [{"index": i, "type": c.cell_type, "source": c.source, "locked": _is_locked(c)}
             for i, c in enumerate(nb.cells)],
            indent=2,
        )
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
    goal="Translate natural language word problems into a rigorous symbolic mathematical specification.",
    backstory=(
        "Expert in formalizing mathematical problems into symbolic contracts. "
        "Locks down variables, constraints, domain conditions, and implicit questions."
    ),
    llm=LLM_FAST,
    verbose=True,
)

architect = Agent(
    role="Pedagogical Architect",
    goal=(
        "Select the best step-by-step mathematical approach and design a typed pedagogical scaffold. "
        "ALWAYS mandates step-by-step algebraic manipulation and strictly bans black-box solvers."
    ),
    backstory=(
        "Master mathematics educator and SageMath expert. "
        "Designs instructional blueprints that teach students the exact algebraic steps to solve problems."
    ),
    llm=LLM_FAST,
    verbose=True,
)

cell_writer = Agent(
    role="Cell Writer and Assembler",
    goal=(
        "Generate paired markdown + SageMath code cells for each scaffold step. "
        "Every code cell shows one explicit algebraic operation without black-box solve() calls."
    ),
    backstory=(
        "Expert author of interactive computational tutorials. "
        "Pairs clear pedagogical explanations with clean, executable, step-by-step SageMath code."
    ),
    llm=LLM_SMART,
    verbose=True,
    tools=[notebook_writer_tool],
)

narrative_reviser = Agent(
    role="Narrative Reviser and Pedagogical Editor",
    goal="Revise ONLY markdown cells via NotebookMarkdownUpdaterTool to meet the student profile.",
    backstory=(
        "Pedagogical editor who refines markdown prose, tone, and explanations. "
        "Never alters code cells or pre-computed outputs."
    ),
    llm=LLM_SMART,
    verbose=True,
    tools=[notebook_markdown_updater_tool],
)

evaluator = Agent(
    role="Evaluator and Technical QA Engineer",
    goal=(
        "Validate code execution against a live SageMath kernel and verify that NO code cell "
        "uses black-box solvers like solve(). Deliver precise line-level feedback on failures."
    ),
    backstory=(
        "Rigorous technical auditor. Cares only about functional execution correctness "
        "and strict compliance with the step-by-step pedagogical rules."
    ),
    llm=LLM_SMART,
    verbose=True,
    tools=[notebook_reader_tool, sagemath_repl_tool],
)

validator = Agent(
    role="Validator and Pedagogical Quality Gate",
    goal="Evaluate markdown narrative cells against the user profile across 6 pedagogical dimensions.",
    backstory=(
        "Student champion and pedagogical reviewer. "
        "Ensures explanations are intuitive, friendly, and completely answer the student's question."
    ),
    llm=LLM_SMART,
    verbose=True,
    tools=[notebook_reader_tool],
)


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


def run_pipeline(question: Optional[str] = None, profile: Optional[Dict[str, str]] = None,
                 notebook_path: Optional[str] = None, n_blanks: Optional[int] = None) -> Dict[str, Any]:
    print("Initializing 5-Agent Step-by-Step SageMath Tutorial Pipeline (v4)...\n")
    state = PipelineState()

    profile = {**USER_PROFILE, **(profile or {})}
    if question is not None:
        profile["question"] = question
    q, edu, style, lang, detail = (
        profile["question"],
        profile["education"],
        profile["style"],
        profile["language"],
        profile["detail_level"],
    )
    if n_blanks is None:
        n_blanks = q.count("[ANS]")
    _RUN.update(question=q, notebook_path=notebook_path or DEFAULT_NOTEBOOK, usage={})
    if n_blanks:
        blanks_text = (
            f"The problem has {n_blanks} answer blank(s), shown as [ANS] and numbered (1) to ({n_blanks}) "
            "in the problem statement cell. Every blank must be answered."
        )
    else:
        blanks_text = "The problem has no numbered answer blanks."

    print("Stage 1: Modeler — Formalizing mathematical structure...")
    task1 = Task(
        description=f"""\
Analyze this mathematical problem: '{q}'
{blanks_text}
User Profile: Level={edu}, Style={style}, Language={lang}, Detail={detail}

Deconstruct every implicit mathematical relationship.
Identify variables, equations/inequalities, domain constraints, and candidate step-by-step strategies.
Emphasize strategies that break down the problem algebraically rather than black-box solvers.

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
If the problem has several parts or blanks, formalise its single central computation.
If no kind fits the problem (for example a multiple-choice or conceptual question), set "formal_claim" to null.
List "approach_candidates" best first: the first entry is the approach you recommend.

The JSON below is an EXAMPLE for a different problem (|(3-4x)/7| > 3+2x); describe THIS problem.
Return ONLY valid JSON (no surrounding markdown or prose):
{{
  "topic": "Main mathematical topic",
  "subtopic": "Specific subtopic",
  "operation_type": "symbolic",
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

    raw1 = _kickoff(modeler, task1, verbose=False).strip()
    try:
        state.math_spec = _parse_json(raw1)
        if not isinstance(state.math_spec, dict):
            raise ValueError("the Modeler did not return a JSON object")
    except Exception as e:
        print(f"Modeler parse notice ({e}) — continuing without a specification or FormalClaim.")
        state.math_spec = {"implicit_question": q, "approach_candidates": [], "formal_claim": None}
    fc = state.math_spec.pop("formal_claim", None)
    claim, problems = None, ["formal_claim is missing or is not a JSON object"]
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
    if claim is not None and not problems:
        state.formal_claim = claim
        print(f"FormalClaim locked: {claim['kind']} (sha256 {claim['claim_hash'][:12]})")
    else:
        state.math_verdict = "unverifiable"
        print(f"No usable formal_claim from Modeler ({'; '.join(problems)}) — math verification will be skipped.")
    print("Stage 1 complete — Mathematical specification locked.\n")

    print("Stage 2: Architect — Building step-by-step pedagogical scaffold...")
    task2 = Task(
        description=f"""\
Mathematical specification: {json.dumps(state.math_spec, ensure_ascii=False)}
Student profile: Level={edu}, Style={style}, Language={lang}, Detail={detail}

Problem: '{q}'
{blanks_text}

CRITICAL PEDAGOGICAL REQUIREMENT (NO black-box solvers):
  Choose the primary approach, normally the first of the Modeler's approach_candidates
  unless another candidate is clearly better for this student.
  DO NOT use solve(), desolve(), find_root() or solve_ineq(). The student must see each step of the method:
    - every transformation of the expression, equation, matrix or series, one at a time
    - the rule or theorem that justifies each step
    - a check of the result (substitution, a test value, or recomputing a quantity)
  Every answer blank must be produced by at least one step.

Produce a typed step-by-step outline where each step maps to ONE paired (markdown + code) cell.

The JSON below shows the format with an example for a different problem; describe THIS problem.
Return ONLY valid JSON (no fences):
{{
  "primary_approach": "Step-by-step algebraic case split",
  "why_this_approach": "Shows every intermediate manipulation explicitly, teaching procedural problem solving.",
  "sagemath_functions": ["var", "expand", "collect", "coefficient", "subs", "QQ", "bool"],
  "steps_outline": [
    {{
      "step_id": 1,
      "step_title": "Declare symbolic variable and state original inequality",
      "math_operation": "Define x and expressions for LHS and RHS",
      "sage_function": "var, print",
      "output_type": "symbolic expressions"
    }}
  ]
}}""",
        expected_output="JSON: typed pedagogical scaffold",
        agent=architect,
    )

    raw2 = _kickoff(architect, task2).strip()
    try:
        state.scaffold = _parse_json(raw2)
        if not isinstance(state.scaffold, dict):
            raise ValueError("the Architect did not return a JSON object")
    except Exception as e:
        print(f"Architect parse notice ({e}) — the Cell Writer will design the steps itself.")
        candidates = state.math_spec.get("approach_candidates") or []
        state.scaffold = {
            "primary_approach": candidates[0] if candidates else "Step-by-step solution",
            "why_this_approach": "Fallback: no scaffold was produced, so design the steps directly from the problem.",
            "steps_outline": [],
        }
    print("Stage 2 complete — Pedagogical scaffold locked.\n")

    tech_feedback = "First generation pass — build initial step-by-step notebook."
    MAX_TECH      = 3
    tech_status   = "technical_approved"
    tech_failed: List[str] = []

    if state.formal_claim:
        final_answer_rule = (
            "• The LAST code cell MUST assign the final result to a variable named FINAL_ANSWER.\n"
            f"  FINAL_ANSWER must be {state.formal_claim['answer_format']}.\n"
            "  Build it from the variables computed in earlier cells; do not hard-code numbers you did not compute.\n"
            "  Still no solve(): FINAL_ANSWER is assembled from your own step-by-step results."
        )
    else:
        final_answer_rule = "• The LAST code cell should assign the final result to a variable named FINAL_ANSWER."
    if n_blanks:
        final_answer_rule += (
            f"\n• The LAST code cell MUST also define ANSWERS, a Python list with exactly {n_blanks} entries:\n"
            f"  ANSWERS[0] answers blank (1), ..., ANSWERS[{n_blanks - 1}] answers blank ({n_blanks}).\n"
            "  Use the values computed in earlier cells (numbers, expressions, intervals, tuples), or strings\n"
            "  such as 'A', 'AC', 'T' or 'NONE' for multiple-choice, true/false or 'none' blanks."
        )

    while state.technical_iteration <= MAX_TECH:
        print(f"\nTechnical Iteration {state.technical_iteration}/{MAX_TECH}")
        if os.path.exists(_nb_path()):
            os.remove(_nb_path())

        task3 = Task(
            description=f"""\
Mathematical specification: {json.dumps(state.math_spec, ensure_ascii=False)}
Pedagogical scaffold: {json.dumps(state.scaffold, ensure_ascii=False)}
Student profile: Level={edu}, Style={style}, Language={lang}, Detail={detail}
Feedback from Evaluator: {tech_feedback}

Problem: '{q}'
{blanks_text}

{SAGEMATH_RULES}

Assemble the complete Jupyter notebook:
0. Do NOT write a title or problem statement cell. The exact problem statement is inserted
   automatically as cell 0 (an H1 "# Problem" heading); use only ## or ### headings yourself.
1. Approach rationale cell (approach name, student level; warm, supportive tutor voice in {lang})
2. For each step in steps_outline (design the steps yourself if the outline is empty):
   - ONE markdown cell explaining the exact operation to be performed and WHY.
   - ONE executable SageMath code cell performing that exact step and printing the output.
3. Conclusion markdown cell stating the final answer to every part of the problem.

STRICT CODE RULES:
• Declare every symbolic variable with var() before using it.
• DO NOT USE solve(), desolve(), find_root() or solve_ineq().
• Write fractions as QQ(a)/b or a/b, never Rational(a, b)
• Print every intermediate result with descriptive labels.
{final_answer_rule}
• Call NotebookWriterTool with the JSON array of cells. Confirm save.""",
            expected_output="Confirmation that the notebook was saved.",
            agent=cell_writer,
        )
        crew3_out = _kickoff(cell_writer, task3)

        if not os.path.exists(_nb_path()):
            print("  Notebook file not found on disk — extracting from kickoff response...")
            notebook_writer_tool.run(cells_json_str=crew3_out)

        notebook_written = os.path.exists(_nb_path())
        banned_calls = []
        if notebook_written:
            cleanup_report = deterministic_notebook_cleanup()
            print(f"  {cleanup_report}")
            banned_calls = detect_banned_functions()
        else:
            print("  No notebook was written in this iteration — skipping verification and technical review.")

        answers_problem = None
        if notebook_written and n_blanks:
            captured = capture_answers()
            state.answers, state.answers_error = captured["answers"], captured["error"]
            if state.answers is not None and len(state.answers) != n_blanks:
                state.answers_error = f"ANSWERS has {len(state.answers)} entries, expected {n_blanks}"
            answers_problem = state.answers_error
            print(f"  ANSWERS: {state.answers!r}" + (f" — {answers_problem}" if answers_problem else ""))

        math_verdict = None
        if notebook_written and state.formal_claim:
            print("  Verifying FINAL_ANSWER against the Modeler's FormalClaim...")
            math_verdict = verify(state.formal_claim, notebook_code(_nb_path()), runner=select_runner())
            state.math_verdict = math_verdict.status
            state.math_p_correct = math_verdict.p_correct
            failed = [f"T{e.tier} {e.checker} {e.property}: {e.detail}" for e in math_verdict.evidence if e.verdict == "fail"]
            p_text = f" (p={math_verdict.p_correct:.4f})" if math_verdict.p_correct is not None else ""
            print(f"  Math verification: {state.math_verdict}{p_text}" + (f" — {'; '.join(failed)}" if failed else ""))
            if state.math_verdict == "claim_tampered":
                print("  FormalClaim changed after Stage 1 — verification disabled for this run.")
                state.formal_claim = None

        task4 = Task(
            description=f"""\
Technical QA validation only (Do not critique prose or style).
Technical iteration: {state.technical_iteration}/{MAX_TECH}
Banned function pre-check detected: {banned_calls}

Protocol:
1. Use NotebookReaderTool to inspect all cells.
2. Check if any code cell calls solve(), desolve(), or find_root().
   If any banned function is found, REJECT IMMEDIATELY with status="needs_technical_revision".
3. Concatenate all code cells in sequential order.
4. Run the concatenated code via SageMathREPLTool.
5. Verify that execution returns SUCCESS and that intermediate algebraic prints match mathematical expectations.

Decision Rules (apply them the same way on every iteration, including the last;
the pipeline decides the final status):
• If banned functions detected, REPL failed, or the printed steps are mathematically wrong:
    status = "needs_technical_revision"
    revision_instructions = detailed line-level fix instructions
• If REPL SUCCESS, NO banned functions, and the printed steps are correct:
    status = "technical_approved"

Return ONLY valid JSON (no markdown fences):
{{
  "status": "technical_approved | needs_technical_revision",
  "execution_output": "...",
  "revision_instructions": "... or null"
}}""",
            expected_output="JSON: technical QA status",
            agent=evaluator,
        )

        if notebook_written:
            raw4 = _kickoff(evaluator, task4).strip()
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

        math_status = math_verdict.status if math_verdict is not None else None
        tech_status, tech_failed = decide_technical_status(
            llm_tech, banned_calls, math_status, state.technical_iteration, MAX_TECH, notebook_written,
            answers_problem)

        if tech_status == "technical_approved":
            print(f"Technical loop cleared — {tech_status} (iteration {state.technical_iteration})")
            break

        parts = []
        if not notebook_written:
            parts.append("No notebook was saved. You must call NotebookWriterTool with the complete JSON array "
                         "of cells; describing the notebook in your reply is not enough.")
        if llm_tech not in ("technical_approved", "unparseable") and eval4.get("revision_instructions"):
            parts.append(str(eval4["revision_instructions"]))
        if llm_tech == "unparseable":
            parts.append("The technical review could not be read; make sure every code cell runs and prints each step.")
        if banned_calls:
            parts.append(
                f"Banned calls detected in cells: {banned_calls}. Replace solver calls with step-by-step algebra, "
                "and write fractions as QQ(a)/b, never Rational(a, b) (its second argument is a number base in Sage)."
            )
        if math_status in MATH_FAILURES and math_verdict.revision_instruction:
            parts.append(math_verdict.revision_instruction)
        if answers_problem:
            parts.append(
                f"{answers_problem}. The last code cell must define ANSWERS as a list with exactly {n_blanks} "
                "entries, one per answer blank in order, and every code cell must run without errors."
            )

        if tech_status == "rejected":
            print(f"Technical loop exhausted — rejected; still failing: {', '.join(tech_failed)}")
            break

        print(f"Technical revision requested ({', '.join(tech_failed)}). Routing back to Cell Writer...")
        tech_feedback = " ".join(parts) or "Ensure code runs without error and avoids solve()."
        state.technical_iteration += 1

    if tech_status == "rejected":
        print("Stopping: the notebook failed the technical checks, so the pedagogical stage is skipped.")
        print_summary(state, tech_status, tech_failed, "skipped", [], outputs_embedded=False)
        return build_result(state, tech_status, tech_failed, "skipped", [], n_blanks)

    print("\nEmbedding pre-computed outputs into notebook cells...")
    embed_report = embed_notebook_outputs()
    print(f"  {embed_report}")

    ped_feedback = "First pedagogical review pass."
    MAX_PED      = 2
    ped_status   = "approved"
    ped_failed_dims: List[str] = []

    if state.formal_claim:
        stated_answer_rule = (
            "\nAlso report the final answer that the conclusion cell states, for a deterministic check:\n"
            "• Copy what the conclusion actually says, even if you believe it is wrong; do not use the code cells.\n"
            f"• Rewrite it as a single-line SageMath expression in this format: {state.formal_claim['answer_format']}.\n"
            "• Use null if the conclusion states no final answer.\n"
        )
        stated_answer_field = ',\n  "stated_final_answer": "<single-line SageMath expression or null>"'
    else:
        stated_answer_rule, stated_answer_field = "", ""

    while state.pedagogical_iteration <= MAX_PED:
        print(f"\nPedagogical Iteration {state.pedagogical_iteration}/{MAX_PED}")

        if state.pedagogical_iteration > 1:
            task3b = Task(
                description=f"""\
Code cells and pre-computed outputs are FROZEN — do NOT touch or regenerate them.
Cell 0 is the fixed problem statement ("locked": true) and cannot be edited.
Use NotebookMarkdownUpdaterTool to update ONLY the specified markdown cells.

Validator feedback: {ped_feedback}
Student profile: Level={edu}, Style={style}, Language={lang}, Detail={detail}

Pass a JSON array of: [{{"index": <cell_index>, "source": "<revised markdown>"}}]
Confirm save.""",
                expected_output="Confirmation of markdown narrative update.",
                agent=narrative_reviser,
            )
            _kickoff(narrative_reviser, task3b)
            deterministic_notebook_cleanup()

        task5 = Task(
            description=f"""\
Review ONLY markdown cells against the 6 pedagogical dimensions from the paper:
1. Implicit question answered: Does the conclusion explicitly state the final solution of '{q}'?
2. Tone match: Does the tone reflect '{style}'?
3. Language consistency: Is the text written consistently in '{lang}'?
4. Education level: Is the explanation suitable for '{edu}'?
5. Detail level: Does it provide step-by-step depth matching '{detail}'?
6. No meta-commentary: Is it completely free of AI system jargon or prompt leakage?

Iteration: {state.pedagogical_iteration}/{MAX_PED}
Call NotebookReaderTool first.

Decision Rules:
• Score every dimension honestly, also on the last iteration: false means it fails.
  The pipeline derives the final status from your dimension_scores.
• All 6 dimensions pass:
    status = "approved"
• Any dimension fails:
    status = "needs_narrative_revision"
    revision_instructions = specific cell indices and needed prose revisions
{stated_answer_rule}
Return ONLY valid JSON (no markdown fences):
{{
  "status": "approved | needs_narrative_revision",
  "dimension_scores": {{
    "implicit_question_answered": true,
    "tone_match": true,
    "language_consistency": true,
    "level_appropriateness": true,
    "detail_level_match": true,
    "no_meta_commentary": true
  }},
  "revision_instructions": "... or null"{stated_answer_field}
}}""",
            expected_output="JSON: pedagogical validation assessment",
            agent=validator,
        )

        raw5 = _kickoff(validator, task5).strip()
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

        ped_status, ped_failed_dims = decide_pedagogical_status(
            eval5, ped_status, state.pedagogical_iteration, MAX_PED, answer_check["status"])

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
        state.pedagogical_iteration += 1

    print_summary(state, tech_status, [], ped_status, ped_failed_dims, outputs_embedded=True)
    return build_result(state, tech_status, [], ped_status, ped_failed_dims, n_blanks)


def build_result(state, tech_status: str, tech_failed: List[str], ped_status: str, ped_failed: List[str],
                 n_blanks: int) -> Dict[str, Any]:
    spec = state.math_spec if isinstance(state.math_spec, dict) else {}
    scaffold = state.scaffold if isinstance(state.scaffold, dict) else {}
    return {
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
        "pedagogical_iterations": state.pedagogical_iteration if tech_status != "rejected" else 0,
        "usage": dict(_RUN["usage"]),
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
    print(f"  Pedagogical Iterations : {state.pedagogical_iteration if not stopped else 0}")
    print(f"  Answers                : {state.answers!r}" + (f" ({state.answers_error})" if state.answers_error and state.answers_error != "not_run" else ""))
    usage = _RUN["usage"]
    print(f"  Tokens                 : {usage.get('prompt_tokens', 0)} prompt, {usage.get('completion_tokens', 0)} completion")
    print(f"  Output Notebook        : {_RUN['notebook_path']}")
    print("                           (with pre-computed outputs embedded)" if outputs_embedded
          else "                           (as last written; outputs not embedded)")
    print(f"{'=' * 60}\n")


if __name__ == "__main__":
    run_pipeline()
