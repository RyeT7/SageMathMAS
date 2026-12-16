import sys
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace

import pytest
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

from cell_repair import apply_patches, diagnose


def test_diagnose_shared_state_and_independent_errors(monkeypatch):
    monkeypatch.setitem(sys.modules, "sage.repl.preparse",
                        SimpleNamespace(preparse=lambda s: s.replace("^", "**")))
    nb = new_notebook(cells=[
        new_code_cell("x = 2^3", metadata={"mas_locked": "setup"}),
        new_markdown_cell("ignored"),
        new_code_cell("y = 1 / 0"),
        new_code_cell("if :"),
        new_code_cell("print(y)"),
        new_code_cell("assert x == 8\nprint('noise', end='')"),
        new_code_cell("raise ValueError('a\\nb')"),
    ])
    calls = []

    def run(code):
        calls.append(code)
        with redirect_stdout(StringIO()) as out:
            exec(code, {})
        return "SUCCESS:\n" + out.getvalue()

    errors = diagnose(nb, run)["errors"]
    assert len(calls) == 1
    assert [e["cell"] for e in errors] == [2, 3, 4, 6]
    assert [e["error"].split(":")[0] for e in errors] == [
        "ZeroDivisionError", "SyntaxError", "NameError", "ValueError"
    ]
    assert errors[-1]["error"] == "ValueError: a\nb"


def test_missing_diagnostics():
    assert diagnose(new_notebook(), None) == {"errors": []}
    with pytest.raises(RuntimeError):
        diagnose(new_notebook(cells=[new_code_cell("x")]), lambda code: "FAILED:")


def test_only_allowed_unlocked_code_changes():
    nb = new_notebook(cells=[
        new_code_cell("setup", metadata={"mas_locked": "setup"}),
        new_code_cell("old", execution_count=3),
        new_markdown_cell("text"),
        new_code_cell("other"),
    ])
    patches = [{"cell": i, "source": "new"} for i in [0, 1, 2, 3, -1, 4]]
    patches.extend({"cell": i, "source": "bad"} for i in [True, "1", []])
    patches.extend([None, {}, {"cell": 1, "source": " "}, {"cell": 1, "source": 42}])
    result = apply_patches(nb, patches, [-1, 0, 1, 2, 4])
    assert [c.source for c in result.cells] == ["setup", "new", "text", "other"]
    assert result.cells[1].execution_count is None
    assert result.cells[1].outputs == []
    assert nb.cells[1].source == "old"
    assert nb.cells[1].execution_count == 3
