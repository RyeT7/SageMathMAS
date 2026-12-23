from unittest.mock import Mock

import nbformat
import pytest

import main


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

    monkeypatch.setattr(main, "_RUN", main._RUN.copy())
    monkeypatch.setattr(main, "_kickoff", kickoff)
    monkeypatch.setattr(main, "_check_spec", Mock(return_value={"status": "approved", "feedback": ""}))
    monkeypatch.setattr(main, "embed_notebook_outputs", lambda: "SUCCESS")
    monkeypatch.setattr(main, "check_structure", lambda *args, **kwargs: [])
    result = main.run_pipeline("p", str(path), max_ped=0, **options)
    assert writer.call_count == expected
    assert result["technical_status"] == "rejected"
