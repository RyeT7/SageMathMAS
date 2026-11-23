import json

from evaluation import run_batch


def _problems(tmp_path):
    rows = [
        {"uid": "P_0000_v1", "id": "P_0000", "variant": "v1", "subject": "S", "topic": "T", "subtopic": "U",
         "level": 2, "keywords": [], "keywords_specific": [], "problem": "x=[ANS] y=[ANS]", "n_blanks": 2,
         "answers": ["1", "2"], "answer_types": ["NV", "NV"], "options": [[], []], "warnings": []},
        {"uid": "P_0001_v1", "id": "P_0001", "variant": "v1", "subject": "S", "topic": "T", "subtopic": "U",
         "level": 3, "keywords": [], "keywords_specific": [], "problem": "boom [ANS]", "n_blanks": 1,
         "answers": ["3"], "answer_types": ["NV"], "options": [[]], "warnings": []},
    ]
    path = tmp_path / "problems.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def test_batch_runs_records_errors_and_resumes(tmp_path):
    calls = []

    def fake_pipeline(question, profile, notebook_path, n_blanks):
        calls.append((question, notebook_path, n_blanks, profile["education"]))
        print("pipeline output")
        if question.startswith("boom"):
            raise RuntimeError("model unavailable")
        return {"technical_status": "technical_approved", "pedagogical_status": "approved",
                "math_verdict": "verified", "answers": ["1", "2"], "usage": {"prompt_tokens": 10}}

    out = tmp_path / "out"
    args = ["--problems", str(_problems(tmp_path)), "--out", str(out), "--education", "University"]
    assert run_batch.main(args, pipeline=fake_pipeline) == 0
    assert [c[0] for c in calls] == ["x=[ANS] y=[ANS]", "boom [ANS]"]
    assert calls[0][1].endswith("notebook.ipynb") and calls[0][2] == 2 and calls[0][3] == "University"

    ok = json.loads((out / "P_0000_v1" / "result.json").read_text(encoding="utf-8"))
    assert ok["expected_answers"] == ["1", "2"] and ok["answers"] == ["1", "2"] and ok["error"] is None
    assert "pipeline output" in (out / "P_0000_v1" / "log.txt").read_text(encoding="utf-8")
    bad = json.loads((out / "P_0001_v1" / "result.json").read_text(encoding="utf-8"))
    assert "model unavailable" in bad["error"]
    assert len((out / "summary.jsonl").read_text(encoding="utf-8").splitlines()) == 2

    calls.clear()
    run_batch.main(args, pipeline=fake_pipeline)
    assert calls == []
    run_batch.main(args + ["--retry-errors"], pipeline=fake_pipeline)
    assert [c[0] for c in calls] == ["boom [ANS]"]
