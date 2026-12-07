import json

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook, new_output

import main_v4 as m
import sagecell_client as sc


def _md(source, role=None):
    c = new_markdown_cell(source)
    if role:
        c.metadata[m.ROLE_KEY] = role
    return c


def _code(source, role="step", figure=False):
    c = new_code_cell(source)
    c.metadata[m.ROLE_KEY] = role
    if figure:
        c.outputs = [new_output("display_data", data={"image/png": "iVBORw0KGgo=", "text/plain": "<Figure>"})]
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
    nb.cells.insert(4, _code("print(1)"))
    assert m.check_structure(nb) == ["intuition_missing", "summary_missing", "visualization_missing", "print_used"]
    late = _complete()
    purpose = late.cells.pop(0)
    late.cells.insert(3, purpose)
    assert "purpose_missing" in m.check_structure(late)
    assert "notebook_did_not_run" in m.check_structure(_complete(), outputs_embedded=False)


def test_decide_statuses_use_structure_and_new_dimensions():
    status, failed = m.decide_technical_status("technical_approved", [], "verified", 1, 3,
                                               structure_problems=["summary_missing"])
    assert status == "needs_technical_revision" and failed == ["structure: summary_missing"]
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
    listed = json.loads(m.notebook_reader_tool.run())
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
