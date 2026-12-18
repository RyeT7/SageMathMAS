import json
import operator
import types
from fractions import Fraction

import nbformat
import pytest
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook, new_output

import main as m
import sagecell_client as sc


def _md(source, role=None):
    c = new_markdown_cell(source)
    if role:
        c.metadata[m.ROLE_KEY] = role
    return c


def _code(source, role="step", figure=False, shown=True):
    c = new_code_cell(source)
    c.metadata[m.ROLE_KEY] = role
    if figure:
        c.outputs = [new_output("display_data", data={"image/png": "iVBORw0KGgo=", "text/plain": "<Figure>"})]
    elif shown:
        c.outputs = [new_output("display_data", data={"text/markdown": "**x:** $x$", "text/plain": "x"})]
    return c


def _complete(question="x = [ANS]"):
    nb = new_notebook()
    nb.cells = [_md("# Lesson\n\n## What you will learn", "purpose"), _md("## The big idea", "intuition"),
                _code("var('x')\nshow_step('x', x)"), _code("g = plot(x, (x, 0, 1))\ng.show()", "visualization", True),
                _code("ANSWERS = [1]"), _md("## Summary\n\n### What you learned", "summary")]
    m.enforce_structure(nb, question)
    return nb


def test_enforce_structure_puts_problem_and_setup_after_purpose():
    nb = _complete()
    assert [m._role(c) or c.metadata.get(m.LOCK_KEY) for c in nb.cells[:4]] == [
        "purpose", m.PROBLEM_STATEMENT_LOCK, m.SETUP_LOCK, "intuition"]
    assert nb.cells[1].source.startswith("## Problem") and "**(1)**" in nb.cells[1].source
    assert "def show_step" in nb.cells[2].source
    again = m.enforce_structure(nb, "x = [ANS]")
    assert again == [] and sum(m._is_locked(c) for c in nb.cells) == 2


def test_show_step_stacks_values_under_the_label():
    ns, shown = {}, []
    exec(m.SETUP_CODE, ns)
    ns.update(display=shown.append, latex=str)
    ns["show_step"]("Multiply by $7$", "a", "b")
    assert [(type(o).__name__, o.data) for o in shown] == [
        ("Markdown", "**Multiply by $7$**"), ("Math", r"\text{a}"), ("Math", r"\text{b}")]


def test_show_step_displays_text_and_booleans_as_text_and_other_values_via_latex():
    ns, shown = {}, []
    exec(m.SETUP_CODE, ns)
    ns.update(display=shown.append, latex=lambda v: f"L({v})")
    ns["show_step"]("t", "50% of a_b", True, 3)
    assert [o.data for o in shown[1:]] == [r"\text{50\% of a\_b}", r"\text{True}", "L(3)"]


def test_show_step_displays_text_inside_lists_and_tuples_as_text():
    ns, shown = {}, []
    exec(m.SETUP_CODE, ns)
    ns.update(display=shown.append, latex=lambda v: f"L({v})")
    ns["show_step"]("t", ["one point", True, 3], ("a_b",), [1, 2])
    assert [o.data for o in shown[1:]] == [r"\left[\text{one point}, \text{True}, L(3)\right]",
                                           r"\left(\text{a\_b}\right)", "L([1, 2])"]


def test_scale_flips_inequality_for_negative_factor():
    class Rel:
        def __init__(self, op, lhs, rhs):
            self.operator, self.lhs, self.rhs = lambda: op, lambda: lhs, lambda: rhs

    ns = {}
    exec(m.SETUP_CODE, ns)
    # -18 > 36 times -0.5 compares 9 with -18: flipped (<) is False, unflipped (>) would be True
    assert ns["scale"](Rel(operator.gt, -18, 36), -0.5) is False
    assert ns["scale"](Rel(operator.gt, -18, 36), 0.5) is False
    assert ns["scale"](Rel(operator.lt, -18, 36), 0.5) is True
    assert ns["scale"](Rel(operator.eq, 2, 2), -1) is True


def test_isolate_puts_x_on_the_left_and_flips_for_negative_coefficient():
    class Lin:
        def __init__(self, a, b=0):
            self.a, self.b = Fraction(a), Fraction(b)

        def __sub__(self, o):
            return Lin(self.a - o.a, self.b - o.b)

        def __mul__(self, c):
            return Lin(self.a * c, self.b * c)

        __rmul__ = __mul__
        __hash__ = object.__hash__

        def __gt__(self, rhs):
            return Rel(operator.gt, self, rhs)

        def __lt__(self, rhs):
            return Rel(operator.lt, self, rhs)

        def expand(self):
            return self

        def degree(self, x):
            return 1 if self.a else 0

        def coefficient(self, x):
            return self.a

        def subs(self, values):
            return self.b

    class Rel:
        def __init__(self, op, lhs, rhs):
            self.operator, self.lhs, self.rhs = lambda: op, lambda: lhs, lambda: rhs

    ns = {}
    exec(m.SETUP_CODE, ns)
    x = Lin(1)
    rel = Rel(operator.gt, Lin(Fraction(-4, 7), Fraction(3, 7)), Lin(2, 3))
    first, collected, solved = ns["isolate"](rel, x)
    assert first is rel
    assert (collected.operator(), collected.lhs().a, collected.rhs()) == (operator.gt, Fraction(-18, 7), Fraction(18, 7))
    assert (solved.operator(), solved.lhs().a, solved.rhs()) == (operator.lt, 1, -1)
    with pytest.raises(ValueError, match="linear in x"):
        ns["isolate"](Rel(operator.gt, Lin(2, 1), Lin(2, 0)), x)


def test_enforce_structure_treats_untagged_title_as_purpose_and_baseline_has_no_setup():
    nb = new_notebook()
    nb.cells = [_md("# My lesson\n\nGoals"), _md("text")]
    changes = m.enforce_problem_statement(nb, "p")
    assert m._role(nb.cells[0]) == "purpose" and nb.cells[1].metadata[m.LOCK_KEY] == m.PROBLEM_STATEMENT_LOCK
    assert len(nb.cells) == 3 and any("purpose" in c for c in changes)
    plain = new_notebook()
    plain.cells = [_md("Solve it.")]
    m.enforce_problem_statement(plain, "p")
    assert plain.cells[0].source == m.problem_statement_markdown("p")


def test_check_structure():
    assert m.check_structure(_complete()) == []
    nb = _complete()
    nb.cells = [c for c in nb.cells if m._role(c) not in ("intuition", "summary")]
    next(c for c in nb.cells if m._role(c) == "visualization").outputs = []
    nb.cells.insert(4, _code("print(1)", shown=False))
    assert m.check_structure(nb) == ["intuition_missing", "summary_missing", "visualization_missing", "print_used",
                                     "silent_code_cell"]
    late = _complete()
    purpose = late.cells.pop(0)
    late.cells.insert(3, purpose)
    assert "purpose_missing" in m.check_structure(late)
    assert "notebook_did_not_run" in m.check_structure(_complete(), outputs_embedded=False)


def test_silent_code_cell():
    nb = _complete()
    nb.cells.insert(4, _code("a = 1", shown=False))
    assert m.check_structure(nb) == ["silent_code_cell"]
    assert "silent_code_cell" not in m.check_structure(nb, outputs_embedded=False)
    locked = _complete()
    assert m._is_locked(locked.cells[2]) and not locked.cells[2].outputs
    assert m.check_structure(locked) == []


def test_long_code_cell():
    def problems(lines, role="step"):
        nb = _complete()
        nb.cells.insert(4, _code("\n\n".join(["a = 1"] * lines), role))
        return m.check_structure(nb)

    assert problems(8) == [] and problems(9) == ["long_code_cell"]
    assert problems(12, "visualization") == [] and problems(13, "visualization") == ["long_code_cell"]
    assert "long_code_cell" not in m.check_structure(_complete(), outputs_embedded=False)
    assert {"silent_code_cell", "long_code_cell"} <= set(m.STRUCTURE_FEEDBACK)


def test_verifier_format_error_does_not_block():
    # the claim may not cover the blanks; the math review judges the answers instead
    assert m.decide_technical_status("technical_approved", [], "format_error", 1, 3) == ("technical_approved", [])
    for verdict in ("incorrect", "execution_error"):
        assert m.decide_technical_status("technical_approved", [], verdict, 3, 3)[1] == [f"verifier: {verdict}"]


def test_decide_statuses_use_structure_and_new_dimensions():
    status, failed = m.decide_technical_status("technical_approved", [], "verified", 1, 3,
                                               structure_problems=["summary_missing"])
    assert status == "needs_technical_revision" and failed == ["structure: summary_missing"]
    # cell length is style: it is fed back to the writer but never blocks technical approval
    assert m.decide_technical_status("technical_approved", [], "verified", 1, 3,
                                     structure_problems=["long_code_cell"]) == ("technical_approved", [])
    status, failed = m.decide_technical_status("technical_approved", [], "verified", 3, 3,
                                               structure_problems=["long_code_cell", "summary_missing"])
    assert status == "rejected" and failed == ["structure: summary_missing"]
    scores = {d: True for d in m.PED_DIMENSIONS}
    assert m.decide_pedagogical_status({"dimension_scores": scores}, "approved", 1, 2) == ("approved", [])
    scores["intuition_built"] = False
    assert m.decide_pedagogical_status({"dimension_scores": scores}, "approved", 2, 2) == (
        "rejected", ["intuition_built"])


def test_outputs_from_events_splits_streams_and_rich_outputs():
    b = "__SEP__"
    events = [
        {"type": "display", "text": "**x:** $1$", "data": {"text/markdown": "**x:** $1$", "text/plain": "x"}},
        {"type": "stream", "name": "stdout", "text": f"{b}\nhello\n"},
        {"type": "display", "text": "[figure]", "data": {"image/png": "AAA", "text/plain": "<Figure>"}},
        {"type": "stream", "name": "stdout", "text": f"{b}\n{b}\n"},
    ]
    outs = m.outputs_from_events(events, b, 3)
    assert outs[0][0].output_type == "display_data" and outs[0][0].data["text/markdown"] == "**x:** $1$"
    assert [o.output_type for o in outs[1]] == ["stream", "display_data"] and outs[1][0].text == "hello\n"
    assert outs[2] == []
    cell = new_code_cell("x")
    cell.outputs = outs[1]
    assert m.has_figure(cell) and m.outputs_text(cell) == "hello\n[figure]"


def test_embed_keeps_outputs_of_cells_that_ran_before_an_error(tmp_path, monkeypatch):
    path = tmp_path / "nb.ipynb"
    nb = new_notebook()
    nb.cells = [new_code_cell("a"), new_code_cell("b"), new_code_cell("c")]
    nbformat.write(nb, str(path))

    def run(script, **kwargs):
        boundary = script.splitlines()[-1].split('"')[1]
        return [{"type": "display", "text": "x", "data": {"text/plain": "x"}},
                {"type": "stream", "name": "stdout", "text": f"{boundary}\n"},
                {"type": "error", "ename": "TypeError", "evalue": "boom",
                 "text": "Traceback\n\x1b[31mTypeError\x1b[0m: boom"}]

    monkeypatch.setattr(m, "run_sagecell_rich", run)
    report = m.embed_notebook_outputs(str(path))
    assert report.startswith("FAILED: Embedded outputs in 2/3 code cells (0 figure(s))")
    assert report.endswith("Traceback\nTypeError: boom")
    cells = nbformat.read(str(path), as_version=4).cells
    assert [m.outputs_text(c) for c in cells] == ["x", "TypeError: boom", ""]
    error = cells[1].outputs[0]
    assert error.output_type == "error" and error.traceback[0] == "Traceback"


def test_sagecell_rich_conversions():
    show_html = {"text/plain": "html", "text/html": "<html>\\(\\displaystyle x^{2}\\)</html>"}
    assert sc.display_text(show_html) == "$\\displaystyle x^{2}$"
    assert sc.notebook_data(show_html) == {"text/latex": "$\\displaystyle \\displaystyle x^{2}$",
                                           "text/plain": "$\\displaystyle x^{2}$"}
    image = {"text/plain": "text/image-filename file", "text/image-filename": "tmp_a.png?m=1"}
    assert sc.display_text(image) == "[figure]"
    data = sc.notebook_data(image, fetch=lambda name: b"\x89PNG" if name == "tmp_a.png?m=1" else None)
    assert data == {"image/png": "iVBORw==", "text/plain": "<Figure>"}
    events = [{"type": "stream", "name": "stdout", "text": "a\n"},
              {"type": "display", "text": "[figure]", "data": {}},
              {"type": "error", "text": "Traceback"}]
    assert sc.events_text(events) == ("a\n[figure]\n", "Traceback")


def test_writer_tool_keeps_roles(tmp_path):
    path = tmp_path / "nb.ipynb"
    m._RUN.update(question="q [ANS]", notebook_path=str(path))
    cells = [{"cell_type": "markdown", "role": "purpose", "source": "# L"},
             {"cell_type": "code", "role": "Visualization", "source": "plot(x).show()"},
             {"cell_type": "markdown", "role": "summary", "source": "## Summary"}]
    assert m.notebook_writer_tool.run(cells_json_str=json.dumps(cells)).startswith("SUCCESS")
    nb = nbformat.read(str(path), as_version=4)
    assert [m._role(c) for c in nb.cells] == ["purpose", "", "", "visualization", "summary"]
    listed = json.loads(m.notebook_json())
    assert listed[1]["locked"] and listed[2]["locked"] and listed[3]["outputs"] == ""


def test_plain_math_detection():
    ok = ("# Lesson\n\n" r"**Step 1.** We expand $(x+1)^2 = x^2 + 2x + 1$ and get $$\frac{3}{4} \le x$$ "
          r"using `show_step`. The figure shows *two* curves. Results in \(x > 0\) hold.")
    assert m.plain_math(ok) == []
    bad = {"x^2 + 1": "power", "sqrt(2)": "function", "2*x": "times", "x <= 3": "relation",
           "π": "unicode", "x > 0": "relation", "3/4": "fraction", "`x^2`": "backticks"}
    for text in bad:
        assert m.plain_math(f"We have {text} here.") != [], text
    nb = _complete()
    nb.cells[3].source = "### Step 1\n\nNow x^2 grows."
    issues = m.notation_issues(nb)
    assert [i["cell"] for i in issues] == [3] and "x^2" in issues[0]["plain_text_math"][0]
    assert "cell 3" in m.notation_feedback(issues)
    nb.cells[1].source = "## Problem\n\nSolve x^2 = 4 [ANS]"
    assert [i["cell"] for i in m.notation_issues(nb)] == [3]


def test_output_notation_check():
    nb = _complete()
    good = new_output("display_data", data={"text/markdown": r"**Derivative $f'(x)$:** $\displaystyle 3x^{2}$"})
    nb.cells[5].outputs = [good]
    assert "output_not_latex" not in m.check_structure(nb)
    bad = new_output("display_data", data={"text/markdown": r"**Value at x=2:** $\displaystyle 4$"})
    nb.cells[5].outputs = [bad]
    assert "output_not_latex" in m.check_structure(nb)


def test_latex_in_json_is_repaired():
    raw = r'[{"cell_type": "markdown", "source": "$\frac{1}{2} \neq \theta \le \sqrt{2}$\nNext line\n\nto go"}]'
    cells = m._parse_json(raw)
    assert cells[0]["source"] == r"$\frac{1}{2} \neq \theta \le \sqrt{2}$" + "\nNext line\n\nto go"
    escaped = r'{"a": "$\\frac{1}{2}$ and \\right) \u00e9"}'
    assert m._parse_json(escaped) == {"a": r"$\frac{1}{2}$ and \right) " + "\u00e9"}
    assert m._parse_json(r'{"a": "\underline{x} \ufoo"}') == {"a": r"\underline{x} \ufoo"}


def test_spacing_before_prime_is_removed():
    assert m.katex_safe(r"$\vec f\,'(1) = f\;'(x) + g\quad'$ and $h\\,'$") == r"$\vec f'(1) = f'(x) + g'$ and $h\\,'$"
    assert m.katex_safe("a, b'") == "a, b'"
    code = r'''show_step(r"Ending velocity $\vec f\,'(1)$", v1)''' + "\n" + r"label = 'gap\,'" + "\n"
    assert m.katex_safe(code, code=True) == r'''show_step(r"Ending velocity $\vec f'(1)$", v1)''' + "\n" + r"label = 'gap\,'" + "\n"
    outs = [new_output("display_data", data={"text/markdown": r"**Velocity $\vec f\,'(t)$:** $\displaystyle 1$"})]
    m.katex_safe_outputs(outs)
    assert outs[0]["data"]["text/markdown"] == r"**Velocity $\vec f'(t)$:** $\displaystyle 1$"


def test_method_only_calls_are_rewritten():
    src = ("trig_part = trig_reduce(trig_part_expanded)\n"
           "s = simplify_full(sqrt(a^2 + b^2))\n"
           "c = collect(expr, x)\n"
           "d = trig_reduce(simplify_full(e))\n"
           "show_step(r\"collect(x) in a label\", c)  # trig_reduce(x) in a comment\n"
           "ok = expr.trig_reduce() + factor(x^2 - 1) + integral(f, x)\n")
    fixed, names = m.fix_method_calls(src)
    assert fixed.splitlines() == [
        "trig_part = trig_part_expanded.trig_reduce()",
        "s = (sqrt(a^2 + b^2)).simplify_full()",
        "c = expr.collect(x)",
        "d = (e.simplify_full()).trig_reduce()",
        "show_step(r\"collect(x) in a label\", c)  # trig_reduce(x) in a comment",
        "ok = expr.trig_reduce() + factor(x^2 - 1) + integral(f, x)"]
    assert sorted(names) == ["collect", "simplify_full", "simplify_full", "trig_reduce", "trig_reduce"]
    assert m._method_calls(fixed) == []


def test_user_defined_names_are_left_alone():
    src = "def collect(items):\n    return list(items)\nroots = collect([1, 2])\n"
    skip = m._defined_names(src)
    assert m.fix_method_calls(src, skip) == (src, [])
    assert m._method_calls("x = collect(") != []


def test_method_calls_fail_the_banned_check_and_get_feedback(tmp_path):
    nb = _complete()
    nb.cells[4].source = "t = trig_reduce("
    path = tmp_path / "nb.ipynb"
    nbformat.write(nb, str(path))
    found = m.detect_banned_functions(str(path))
    assert found and found[0]["banned_calls"] == ["trig_reduce() as a function"]
    assert "expr.trig_reduce()" in m.method_call_feedback(["trig_reduce"])
    nb.cells[4].source = "t = trig_reduce(cos(x)^2)"
    nbformat.write(nb, str(path))
    m._RUN["question"] = "x = [ANS]"
    m.deterministic_notebook_cleanup(str(path))
    cleaned = nbformat.read(str(path), as_version=4)
    assert any(c.source == "t = (cos(x)^2).trig_reduce()" for c in cleaned.cells)
    assert m.detect_banned_functions(str(path)) == []


def test_newlines_and_tabs_in_code_are_not_taken_for_latex():
    raw = r'[{"cell_type": "code", "source": "t = var(\"t\")\nu = var(\"u\")\nnot_done = True\ne = 2\nif e:\n\ttext = 1\n\tto = 2"}]'
    assert m._parse_json(raw)[0]["source"] == 't = var("t")\nu = var("u")\nnot_done = True\ne = 2\nif e:\n\ttext = 1\n\tto = 2'
    label = r'{"source": "show_step(r\"$x \ne 0$ and $\nu \to \infty$\", v)\nnu = 1"}'
    assert m._parse_json(label)["source"] == "show_step(r\"$x \\ne 0$ and $\\nu \\to \\infty$\", v)\nnu = 1"
    md = r'{"source": "## Step\n\nThe rate $\nu$ grows.\nThe $\frac{a}{b} \neq \beta$, and \begin{aligned} x \end{aligned}"}'
    assert m._parse_json(md)["source"] == (
        "## Step\n\nThe rate $\\nu$ grows.\nThe $\\frac{a}{b} \\neq \\beta$, and \\begin{aligned} x \\end{aligned}")


def test_display_math_and_cleanup_keep_latex_newline_commands():
    raw = r'{"source": "$$\nu = \frac{1}{2}$$ and $$x \ne 0$$\nnot math"}'
    assert m._parse_json(raw)["source"] == "$$\\nu = \\frac{1}{2}$$ and $$x \\ne 0$$\nnot math"
    literal = r"Step 1\nThe gradient is $\nabla f = (1, 2)$ and $$\nu \ne 0$$\nnot here\\nNext"
    assert m.unescape_newlines(literal) == (
        "Step 1\nThe gradient is $\\nabla f = (1, 2)$ and $$\\nu \\ne 0$$\nnot here\nNext")


def test_applied_function_calls_become_subs():
    src = ("var('t k t0 x y')\n"
           "v = function('v')(t)\n"
           "w = function('w')(x, y)\n"
           "initial_condition = v(0) == 77\n"
           "at_t0 = v(t0) + w(1, 2) + v(t)\n"
           "keyword = v(t=0)\n"
           "label = show_step(r\"Condition v(0) = 77\", initial_condition)\n")
    applied = m.applied_functions(src)
    assert applied == {"v": ["t"], "w": ["x", "y"]}
    fixed, changes = m.fix_applied_function_calls(src, applied)
    assert fixed.splitlines()[3:] == [
        "initial_condition = v.subs(t=0) == 77",
        "at_t0 = v.subs(t=t0) + w.subs(x=1, y=2) + v",
        "keyword = v(t=0)",
        "label = show_step(r\"Condition v(0) = 77\", initial_condition)"]
    assert changes == ["v(0)", "v(t0)", "w(1, 2)", "v(t)"]


def test_applied_function_fix_leaves_other_forms_alone():
    plain = "v = function('v')\node = diff(v(t), t) == -v(t)\nic = v(0) == 77\n"
    assert m.applied_functions(plain) == {}
    reassigned = "v = function('v')(t)\nv = 3*t\nx = v(1)\n"
    assert m.applied_functions(reassigned) == {}
    wrong_arity = "w = function('w')(x, y)\nz = w(1)\n"
    assert m.fix_applied_function_calls(wrong_arity, m.applied_functions(wrong_arity)) == (wrong_arity, [])


def test_cleanup_rewrites_applied_function_calls_across_cells(tmp_path):
    nb = _complete()
    nb.cells[4].source = "var('t')\nv = function('v')(t)"
    nb.cells[5].source = "ic = v(0) == 77"
    path = tmp_path / "nb.ipynb"
    nbformat.write(nb, str(path))
    m._RUN["question"] = "x = [ANS]"
    report = m.deterministic_notebook_cleanup(str(path))
    cleaned = nbformat.read(str(path), as_version=4)
    assert any(c.source == "ic = v.subs(t=0) == 77" for c in cleaned.cells) and "fix" in report


def test_capture_answers_uses_given_code_without_reading_the_file(tmp_path, monkeypatch):
    scripts = []
    monkeypatch.setattr(m, "_execute_sagemath", lambda code: scripts.append(code) or "SUCCESS:\n")
    m.capture_answers(str(tmp_path / "missing.ipynb"), code="ANSWERS = [1]")
    assert scripts[0].startswith("ANSWERS = [1]\ntry:")


@pytest.mark.parametrize("failures", [1, 2])
def test_kickoff_retries_a_connection_error_once(monkeypatch, failures):
    spent = {"prompt_tokens": 0}
    calls = []

    class FakeCrew:
        def __init__(self, **kwargs):
            pass

        def kickoff(self):
            calls.append(1)
            spent["prompt_tokens"] += 10
            if len(calls) <= failures:
                raise ConnectionError("Failed to connect to OpenAI API: Request timed out.")
            return "done"

    llm = types.SimpleNamespace(get_token_usage_summary=lambda: types.SimpleNamespace(**spent))
    monkeypatch.setattr(m, "Crew", FakeCrew)
    monkeypatch.setitem(m._RUN, "usage", {})
    monkeypatch.setitem(m._RUN, "timings", {"modeler": 1.0})
    agent = types.SimpleNamespace(llm=llm)
    if failures == 1:
        assert m._kickoff(agent, None, "modeler") == "done"
        assert m._RUN["usage"]["prompt_tokens"] == 20 and m._RUN["timings"]["modeler"] >= 1.0
    else:
        with pytest.raises(ConnectionError):
            m._kickoff(agent, None, "modeler")
    assert len(calls) == 2


@pytest.mark.parametrize("evaluation, expected", [
    ({}, None), ({"prose_fixes": None}, None), ({"prose_fixes": "null"}, None), ({"prose_fixes": " "}, None),
    ({"prose_fixes": "Cell 5: x < -1."}, "Cell 5: x < -1."),
])
def test_prose_fixes_of(evaluation, expected):
    assert m.prose_fixes_of(evaluation) == expected


def test_prose_errors_go_to_the_narrative_reviser_not_the_cell_writer(tmp_path, monkeypatch):
    stages = []
    replies = {
        "evaluator": {"status": "technical_approved", "prose_fixes": "Cell 5: the interval is wrong."},
        "validator": {"status": "approved", "dimension_scores": {d: True for d in m.PED_DIMENSIONS}},
    }

    def kickoff(agent, task, stage, verbose=True):
        stages.append((stage, task.description))
        if stage == "modeler":
            return '{"formal_model":["p"],"formal_claim":null}'
        if stage in ("spec_review", "math_review"):
            return '{"status":"approved","feedback":""}'
        if stage == "cell_writer":
            nbformat.write(_complete("p"), m._nb_path())
        return json.dumps(replies.get(stage, {}))

    monkeypatch.setattr(m, "_kickoff", kickoff)
    monkeypatch.setattr(m, "embed_notebook_outputs", lambda: "SUCCESS")
    monkeypatch.setattr(m, "check_structure", lambda nb, outputs_embedded=True: [])
    for key in list(m._RUN):
        monkeypatch.setitem(m._RUN, key, m._RUN[key])
    result = m.run_pipeline("p", notebook_path=str(tmp_path / "nb.ipynb"))
    assert [s for s, _ in stages] == ["modeler", "spec_review", "architect", "cell_writer", "evaluator",
                                      "math_review", "narrative_reviser",
                                      "validator"]
    assert "Correct these factual errors in the text: Cell 5: the interval is wrong." in stages[6][1]
    assert result["pedagogical_iterations"] == 1


def test_ablation_runs_one_technical_pass_and_no_pedagogical_loop(tmp_path, monkeypatch):
    stages = []
    replies = {"evaluator": {"status": "needs_technical_revision", "revision_instructions": "fix"}}

    def kickoff(agent, task, stage, verbose=True):
        stages.append(stage)
        if stage == "modeler":
            return '{"formal_model":["p"],"formal_claim":null}'
        if stage in ("spec_review", "math_review"):
            return '{"status":"approved","feedback":""}'
        if stage == "cell_writer":
            nbformat.write(_complete("p"), m._nb_path())
        return json.dumps(replies.get(stage, {}))

    monkeypatch.setattr(m, "_kickoff", kickoff)
    monkeypatch.setattr(m, "embed_notebook_outputs", lambda: "SUCCESS")
    monkeypatch.setattr(m, "check_structure", lambda nb, outputs_embedded=True: [])
    for key in list(m._RUN):
        monkeypatch.setitem(m._RUN, key, m._RUN[key])
    for review, status in (("needs_technical_revision", "rejected"), ("technical_approved", "technical_approved")):
        stages.clear()
        replies["evaluator"]["status"] = review
        result = m.run_pipeline("p", notebook_path=str(tmp_path / "nb.ipynb"), max_tech=1, max_ped=0)
        assert stages == ["modeler", "spec_review", "architect", "cell_writer", "evaluator", "math_review"]
        assert result["technical_status"] == status and result["technical_iterations"] == 1
        assert result["pedagogical_status"] == "skipped" and result["pedagogical_iterations"] == 0
        assert result["model"] == m.OPENAI_MODEL.removeprefix("openai/")


def test_iteration_rank_prefers_a_running_verified_notebook():
    crashed = m.iteration_rank(False, "the notebook did not run to the end: SyntaxError", "execution_error", 4)
    ran_unverified = m.iteration_rank(True, None, "format_error", 2)
    ran_verified_style_only = m.iteration_rank(True, None, "verified", 1)
    ran_verified_clean = m.iteration_rank(True, None, "verified", 0)
    assert crashed < ran_unverified < ran_verified_style_only < ran_verified_clean
    assert m.iteration_rank(True, "ANSWERS has 1 entries, expected 2", "verified", 1) < ran_unverified
    assert m.iteration_rank(True, None, None, 0) > m.iteration_rank(True, None, "incorrect", 0)


def test_sagemath_rules_name_the_matrix_and_label_pitfalls():
    assert "A*v" in m.SAGEMATH_RULES and "QQ(29)/10" in m.SAGEMATH_RULES and "mathtext" in m.SAGEMATH_RULES


def test_rejected_run_keeps_its_best_iteration_and_revisions_see_the_previous_notebook(tmp_path, monkeypatch):
    monkeypatch.setattr(m, "diagnose", lambda nb, run: {"errors": []})
    writes, embeds = [], iter(["SUCCESS", "FAILED: the notebook raised an error", "FAILED: again"])

    def kickoff(agent, task, stage, verbose=True):
        if stage == "modeler":
            return '{"formal_model":["p"],"formal_claim":null}'
        if stage in ("spec_review", "math_review"):
            return '{"status":"approved","feedback":""}'
        if stage == "cell_writer":
            writes.append(task.description)
            nb = _complete("p")
            nb.metadata["attempt"] = len(writes)
            nbformat.write(nb, m._nb_path())
        return json.dumps({"status": "needs_technical_revision", "revision_instructions": "fix"}
                          if stage == "evaluator" else {})

    monkeypatch.setattr(m, "_kickoff", kickoff)
    monkeypatch.setattr(m, "embed_notebook_outputs", lambda: next(embeds))
    monkeypatch.setattr(m, "check_structure", lambda nb, outputs_embedded=True: [])
    for key in list(m._RUN):
        monkeypatch.setitem(m._RUN, key, m._RUN[key])
    path = tmp_path / "nb.ipynb"
    result = m.run_pipeline("p", notebook_path=str(path), max_tech=3, max_ped=0)
    assert result["technical_status"] == "rejected" and len(writes) == 3
    assert nbformat.read(str(path), as_version=4).metadata["attempt"] == 1
    assert "Your previous notebook" not in writes[0]
    assert all("Your previous notebook" in w for w in writes[1:])


def test_format_feedback_keeps_the_blank_answers_in_their_own_form():
    assert "ANSWERS" in m.FORMAT_SCOPE and "FINAL_ANSWER" in m.FORMAT_SCOPE
    assert "column vectors" in m.MODELER_CONVENTIONS


def test_output_verbatim_flags_string_rendered_by_latex():
    nb = _complete()
    assert m.output_verbatim(nb) == [] and "output_verbatim" not in m.check_structure(nb)
    nb.cells[4].outputs = [new_output("display_data", data={"text/latex": r"$$\verb|hello|$$"})]
    assert m.output_verbatim(nb) and "output_verbatim" in m.check_structure(nb)
    assert "output_verbatim" in m.STRUCTURE_FEEDBACK
    nb.cells[4].outputs = [new_output("display_data", data={"text/latex": r"\texttt{a}"})]
    assert m.output_verbatim(nb)


def test_delimit_bare_latex_wraps_array_equation():
    text = (r"Find $a$ and $b$ such that \left\lbrack \begin{array}{r} 5 \\ 2 \\ 7 \end{array} \right\rbrack="
            r"a \left\lbrack \begin{array}{r} 1 \\ 2 \\ 3 \end{array} \right\rbrack.")
    out = m.delimit_bare_latex(text)
    assert out == (r"Find $a$ and $b$ such that $\left\lbrack \begin{array}{r} 5 \\ 2 \\ 7 \end{array} \right\rbrack="
                   r"a \left\lbrack \begin{array}{r} 1 \\ 2 \\ 3 \end{array} \right\rbrack$.")


def test_delimit_bare_latex_numbers_blanks_in_order_inside_and_outside_math():
    text = r"Fill \begin {array}{cc} [ANS] & [ANS] \\ 1 & 2 \end{array} then x = [ANS]"
    out = m.delimit_bare_latex(text)
    assert out == (r"Fill $\begin {array}{cc} \boxed{(1)}\ \underline{\quad} & \boxed{(2)}\ \underline{\quad} \\ 1 & 2 "
                   r"\end{array}$ then x = **(3)** \_\_\_")
    assert m.problem_statement_markdown(text).endswith(out)


def test_delimit_bare_latex_leaves_safe_text_alone():
    for text in (r"Solve $\frac{1}{2}x = 3$ and $$\sqrt{x}$$ or \(\vec{v}\).", "Find all x with 5x^{2}-160x+y^{2}+79=0.",
                 "Plain English, no math.", r"Unbalanced \left( x and more words"):
        assert m.delimit_bare_latex(text) == text
    assert m.delimit_bare_latex(r"Use \frac{1}{2} of the cake.") == r"Use $\frac{1}{2}$ of the cake."


def test_delimit_bare_latex_keeps_spacing_commands_and_the_lead_in_inside_one_run():
    text = r"is defined. z=\sin\!\left(6x^{4}y-6xy^{4}\right). $z_x=$ [ANS]"
    assert m.delimit_bare_latex(text) == r"is defined. $z=\sin\!\left(6x^{4}y-6xy^{4}\right)$. $z_x=$ **(1)** \_\_\_"
    assert m.delimit_bare_latex(r"Let y=5x+\frac{1}{2} hold.") == r"Let $y=5x+\frac{1}{2}$ hold."
    assert m.delimit_bare_latex(r"Function: \vec f(t)") == r"Function: $\vec f(t)$"
    assert m.delimit_bare_latex(r"See the\frac{1}{2}") == r"See the$\frac{1}{2}$"


def test_delimit_bare_latex_terminates_on_stray_closers_and_wraps_brace_systems():
    for text in (r"a \right) b", r"x \end{array} y"):
        assert m.delimit_bare_latex(text) == text
    system = r"solve: \left\{\begin{array}{rcr} x_1 &-& x_2 \cr 4x_1 &=& 7 \end{array} \right. then"
    assert m.delimit_bare_latex(system) == (
        r"solve: $\left\{\begin{array}{rcr} x_1 &-& x_2 \cr 4x_1 &=& 7 \end{array} \right.$ then")
