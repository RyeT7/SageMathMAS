import json
from types import SimpleNamespace

import nbformat
import pytest

import main_v4 as m
from blank_schema import validate_answers


@pytest.fixture
def trial(tmp_path, monkeypatch):
    path = tmp_path / "test.ipynb"
    calls = []
    approved = {"status": "approved", "feedback": ""}
    spec = {"formal_claim": None, "blank_schema": [{"type": "scalar"}]}
    replies = {"modeler": spec, "modeler_revision": spec, "architect": {},
               "spec_review": approved, "math_review": approved,
               "evaluator": {"status": "technical_approved"}}

    def kickoff(agent, task, stage, verbose=True):
        calls.append((stage, task.description))
        if stage == "cell_writer":
            cells = [nbformat.v4.new_code_cell(src) for src in ["x = 2", "y = x", "ANSWERS = [y]"]]
            nbformat.write(nbformat.v4.new_notebook(cells=cells), path)
            return "done"
        value = replies[stage]
        return json.dumps(next(value) if hasattr(value, "__next__") else value)

    def run(question="Find the value [ANS]", attempts=2):
        return m.run_pipeline(question, str(path), max_tech=attempts, max_ped=0)

    monkeypatch.setattr(m, "_RUN", m._RUN.copy())
    monkeypatch.setattr(m, "_kickoff", kickoff)
    monkeypatch.setattr(m, "check_structure", lambda *args, **kwargs: [])
    monkeypatch.setattr(m, "embed_notebook_outputs", lambda: "SUCCESS")
    monkeypatch.setattr(m, "capture_answers", lambda **kwargs: {"answers": ["2"], "error": None})
    monkeypatch.setattr(m, "select_runner", lambda: None)
    monkeypatch.setattr(m, "verify", lambda *a, **kw: SimpleNamespace(status="verified", p_correct=1, evidence=[]))
    return run, calls, replies, path


def test_clock_spec_repaired_before_writer(trial):
    run, calls, replies, path = trial
    for stage, factor in (("modeler", "1"), ("modeler_revision", "60")):
        claim = {"kind": "equality", "vars": ["t"], "objects": {
            "lhs_op": "diff", "expr": "49*pi*t/" + factor, "order": 1, "var": "t"}}
        replies[stage] = dict(replies[stage], formal_claim=claim)
    replies["spec_review"] = iter([{"status": "revise", "feedback": "Convert the hourly rate to minutes."},
                                   replies["spec_review"]])
    result = run("Minute hand length 7, area rate per minute [ANS]")
    assert result["formal_claim"]["objects"]["expr"] == "49*pi*t/60"
    assert [s for s, _ in calls][:5] == ["modeler", "spec_review", "modeler_revision", "spec_review", "architect"]
    assert "Convert the hourly rate" in calls[2][1]
    assert result["math_verdict"] == "verified"


def test_bad_spec_blocks_generation(trial):
    run, calls, replies, path = trial
    replies["spec_review"] = {}
    result = run()
    assert result["technical_status"] == "rejected" and result["technical_iterations"] == 0
    assert not path.exists() and len(result["spec_reviews"]) == 2


def test_shifted_vector_rejected(trial, monkeypatch):
    run, calls, replies, path = trial
    monkeypatch.setattr(m, "capture_answers", lambda **kwargs: {"answers": ["(5,4,4)"], "error": None})
    result = run()
    assert result["technical_status"] == "rejected"
    assert "Blank 1: expected scalar" in result["answers_error"]
    assert "Blank 1: expected scalar" in [p for s, p in calls if s == "cell_writer"][1]


def test_review_requires_repair_and_keeps_verdict_separate(trial):
    run, calls, replies, path = trial
    replies["math_review"] = iter([{"status": "revise", "feedback": "Check the missing root."},
                                   replies["math_review"]])
    result = run()
    assert result["technical_status"] == "technical_approved"
    assert result["math_verdict"] == "unverifiable" and result["math_p_correct"] is None
    assert "Check the missing root" in [p for s, p in calls if s == "cell_writer"][1]
    assert [r["status"] for r in result["math_reviews"]] == ["revise", "approved"]


def test_invalid_review_rejects(trial):
    run, calls, replies, path = trial
    replies["math_review"] = {}
    assert "math_review: invalid" in run()["technical_failed"]


def test_only_failing_cells_replaced_then_full_recheck(trial, monkeypatch):
    run, calls, replies, path = trial
    runs = iter(["FAILED: missing cm", "SUCCESS"])
    monkeypatch.setattr(m, "embed_notebook_outputs", lambda: next(runs))
    monkeypatch.setattr(m, "diagnose", lambda nb, run: {"errors": [{"cell": 3, "error": "missing cm"}]})
    replies["cell_repair"] = [{"cell": 2, "source": "x = 77"}, {"cell": 3, "source": "y = x + 0"}]
    result = run()
    assert result["technical_status"] == "technical_approved"
    assert result["cell_repairs"][0]["changed"] == [3]
    assert [c.source for c in nbformat.read(path, 4).cells[2:]] == ["x = 2", "y = x + 0", "ANSWERS = [y]"]
    assert [s for s, _ in calls].count("cell_writer") == 1


def test_equation_interval_and_multiple_choice():
    schema = [{"type": "equation"}, {"type": "interval"}, {"type": "multiple_choice", "choices": ["A", "B", "C"]}]
    assert validate_answers(schema, ["y == x^2", "(-oo, 1]", "A and C"]) == []
    assert len(validate_answers(schema, ["3", "7", "A,D"])) == 3


def test_verified_central_claim_does_not_bypass_other_blanks(trial, monkeypatch):
    run, calls, replies, path = trial
    replies["modeler"] = {"blank_schema": [{"type": "scalar"}] * 2,
                          "formal_claim": {"kind": "equality", "vars": ["x"],
                                           "objects": {"lhs_op": "diff", "expr": "2*x", "var": "x", "order": 1}}}
    monkeypatch.setattr(m, "capture_answers", lambda **kwargs: {"answers": ["2", "4"], "error": None})
    replies["math_review"] = {"status": "revise", "feedback": "Second derivative should be zero."}
    result = run("Derivatives of 2x: first [ANS], second [ANS]", attempts=1)
    assert result["math_verdict"] == "verified"
    assert result["technical_failed"] == ["math_review: revise"]
