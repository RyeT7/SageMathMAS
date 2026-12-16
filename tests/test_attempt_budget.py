from unittest.mock import Mock

import nbformat
import pytest

import main_v4
from evaluation import baseline


@pytest.mark.parametrize("run, options, expected", [
    (baseline.run_baseline, {}, 1),
    (baseline.run_repair, {}, 4),
    (baseline.run_repair, {"max_repairs": 10}, 4),
])
def test_failed_attempts(tmp_path, monkeypatch, run, options, expected):
    attempt = Mock(return_value={
        "reply": "", "usage": {}, "answers": {"error": "missing"}, "verdict": None,
        "nb": nbformat.v4.new_notebook(), "embedded": False,
    })
    monkeypatch.setattr(baseline, "_client", object)
    monkeypatch.setattr(baseline, "_attempt", attempt)
    monkeypatch.setattr(baseline, "_problems", lambda *args: ["missing"])
    result = run("[ANS]", str(tmp_path / "nb.ipynb"), **options)
    assert attempt.call_count == expected
    if run is baseline.run_repair:
        assert result["repair_rounds"] == expected - 1


@pytest.mark.parametrize("options, expected", [({}, 4), ({"max_tech": 1}, 1)])
def test_pipeline_writer_budget(tmp_path, monkeypatch, options, expected):
    path = tmp_path / "nb.ipynb"
    writer = Mock(side_effect=lambda: nbformat.write(nbformat.v4.new_notebook(), path))

    def kickoff(agent, task, stage, verbose=True):
        if stage == "modeler":
            return '{"question":"p"}'
        if stage == "cell_writer":
            writer()
        if stage == "evaluator":
            return '{"status":"needs_technical_revision","revision_instructions":"fix"}'
        return "{}"

    monkeypatch.setattr(main_v4, "_RUN", main_v4._RUN.copy())
    monkeypatch.setattr(main_v4, "_kickoff", kickoff)
    monkeypatch.setattr(main_v4, "_check_spec", Mock(return_value={"status": "approved", "feedback": ""}))
    monkeypatch.setattr(main_v4, "embed_notebook_outputs", lambda: "SUCCESS")
    monkeypatch.setattr(main_v4, "check_structure", lambda *args, **kwargs: [])
    result = main_v4.run_pipeline("p", str(path), max_ped=0, **options)
    assert writer.call_count == expected
    assert result["technical_status"] == "rejected"
