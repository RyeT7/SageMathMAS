import json
import os

import pytest

from evaluation import run_batch
from evaluation.grade_tolerant import SAGECELL_DOWN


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

    def fake_pipeline(question, notebook_path, n_blanks):
        calls.append((question, notebook_path, n_blanks))
        print("pipeline output")
        if question.startswith("boom"):
            raise RuntimeError("model unavailable")
        return {"technical_status": "technical_approved", "pedagogical_status": "approved",
                "math_verdict": "verified", "answers": ["1", "2"], "usage": {"prompt_tokens": 10}}

    out = tmp_path / "out"
    args = ["--problems", str(_problems(tmp_path)), "--out", str(out)]
    assert run_batch.main(args, pipeline=fake_pipeline) == 2
    assert [c[0] for c in calls] == ["x=[ANS] y=[ANS]", "boom [ANS]"]
    assert calls[0][1].endswith("notebook.ipynb") and calls[0][2] == 2
    with pytest.raises(SystemExit):
        run_batch.main(args + ["--education", "University"], pipeline=fake_pipeline)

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


def test_ablation_and_tag(tmp_path, monkeypatch):
    calls = []

    def fake(question, notebook_path, n_blanks, **extra):
        calls.append(extra)
        return {}

    monkeypatch.setattr(run_batch, "DEFAULT_OUT", {k: str(tmp_path / k) for k in run_batch.DEFAULT_OUT})
    args = ["--problems", str(_problems(tmp_path)), "--limit", "1"]

    def system_of(folder):
        return json.loads((tmp_path / folder / "P_0000_v1" / "result.json").read_text(encoding="utf-8"))["system"]

    run_batch.main(args + ["--system", "ablation"], pipeline=fake)
    assert calls[-1] == {"max_tech": 1, "max_ped": 0} and system_of("ablation") == "ablation"
    run_batch.main(args + ["--system", "baseline", "--tag", "m2"], pipeline=fake)
    assert calls[-1] == {"claim": None} and system_of("baseline_m2") == "baseline_m2"
    run_batch.main(args + ["--tag", "g"], pipeline=fake)
    assert calls[-1] == {} and system_of("pipeline_g") == "pipeline_g"
    with pytest.raises(SystemExit):
        run_batch.main(args + ["--samples", "2"], pipeline=fake)


class APIConnectionError(Exception):
    pass


def test_exit_code_and_attempt_count_follow_error_kind(tmp_path):
    state = {"boom": APIConnectionError("down")}

    def pipeline(question, notebook_path, n_blanks):
        if question.startswith("boom") and state["boom"]:
            raise state["boom"]
        return {}

    out = tmp_path / "out"
    args = ["--problems", str(_problems(tmp_path)), "--out", str(out), "--retry-errors"]
    assert run_batch.main(args, pipeline=pipeline) == 1
    bad = json.loads((out / "P_0001_v1" / "result.json").read_text(encoding="utf-8"))
    assert bad["error_transient"] is True and bad["attempt"] == 1
    state["boom"] = ValueError("bad prompt")
    assert run_batch.main(args, pipeline=pipeline) == 2
    bad = json.loads((out / "P_0001_v1" / "result.json").read_text(encoding="utf-8"))
    assert bad["error_transient"] is False and bad["attempt"] == 2
    state["boom"] = None
    assert run_batch.main(args, pipeline=pipeline) == 0
    ok = json.loads((out / "P_0001_v1" / "result.json").read_text(encoding="utf-8"))
    assert ok["error"] is None and ok["attempt"] == 3


def test_sagecell_outage_while_capturing_answers_is_not_an_error(tmp_path):
    down = f"{SAGECELL_DOWN} after 3 attempts"
    out = tmp_path / "out"
    args = ["--problems", str(_problems(tmp_path)), "--out", str(out), "--limit", "1"]
    assert run_batch.main(args, pipeline=lambda **kw: {"answers": None, "answers_error": down}) == 0
    rec = json.loads((out / "P_0000_v1" / "result.json").read_text(encoding="utf-8"))
    assert rec["error"] is None and rec["answers_error"] == down


def test_sagecell_outage_during_run_is_transient_and_rerun_clears_it(tmp_path):
    import sagecell_client

    down = [True]

    def fake(question, notebook_path, n_blanks):
        if down[0]:
            sagecell_client.outages += 1
        return {"technical_status": "technical_rejected", "answers": ["1"]}

    out = tmp_path / "out"
    args = ["--problems", str(_problems(tmp_path)), "--uids", "P_0000_v1", "--out", str(out)]
    assert run_batch.main(args, pipeline=fake) == 1
    rec = json.loads((out / "P_0000_v1" / "result.json").read_text(encoding="utf-8"))
    assert "SageCell outage" in rec["error"] and rec["error_transient"] is True
    assert rec["technical_status"] == "technical_rejected"

    down[0] = False
    assert run_batch.main(args + ["--retry-errors"], pipeline=fake) == 0
    rec = json.loads((out / "P_0000_v1" / "result.json").read_text(encoding="utf-8"))
    assert rec["error"] is None and rec["attempt"] == 2


def test_retry_crashed_reruns_only_notebooks_that_did_not_run(tmp_path):
    out = tmp_path / "out"
    for uid, err in (("crashed", "the notebook did not run to the end: NameError"), ("fine", None)):
        (out / uid).mkdir(parents=True)
        (out / uid / "result.json").write_text(json.dumps({"uid": uid, "error": None, "answers_error": err}), encoding="utf-8")
    assert run_batch.is_done(str(out), "crashed") and run_batch.is_done(str(out), "crashed", retry_errors=True)
    assert not run_batch.is_done(str(out), "crashed", retry_crashed=True)
    assert run_batch.is_done(str(out), "fine", retry_errors=True, retry_crashed=True)


def test_hidden_dropdown_options_are_shown_with_the_problem():
    problem = {"problem": "(a) p(x,y) [ANS] (b) p(x,y) [ANS] Then p = [ANS]",
               "answer_types": ["MCS", "MCS", "NV"],
               "options": [["is a joint density function", "is not a joint density function"],
                           ["is a joint density function", "is not a joint density function"], []]}
    text = run_batch.problem_text(problem)
    assert text.count("[ANS]") == 3
    assert "Choices for blank (1): is a joint density function | is not a joint density function" in text
    assert "blank (3)" not in text
    shown = {"problem": "Is it Increasing or Decreasing? [ANS]", "answer_types": ["MCS"],
             "options": [["Increasing", "Decreasing"]]}
    assert run_batch.problem_text(shown) == shown["problem"]


def test_repair_system_gets_claims_like_baseline(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(run_batch, "DEFAULT_OUT", {k: str(tmp_path / k) for k in run_batch.DEFAULT_OUT})
    assert "repair" in run_batch.DEFAULT_OUT
    claims = tmp_path / "claims" / "P_0000_v1"
    claims.mkdir(parents=True)
    (claims / "result.json").write_text(json.dumps({"formal_claim": {"kind": "k"}}), encoding="utf-8")

    def fake(question, notebook_path, n_blanks, **extra):
        calls.append(extra)
        return {}

    args = ["--problems", str(_problems(tmp_path)), "--limit", "1", "--system", "repair",
            "--claims-from", str(tmp_path / "claims")]
    run_batch.main(args, pipeline=fake)
    assert calls == [{"claim": {"kind": "k"}}]
    rec = json.loads((tmp_path / "repair" / "P_0000_v1" / "result.json").read_text(encoding="utf-8"))
    assert rec["system"] == "repair"


def test_retry_removes_stale_notebook_and_keeps_attempt_history(tmp_path):
    seen = []
    state = {"fail": True}

    def pipeline(question, notebook_path, n_blanks):
        seen.append(os.path.exists(notebook_path))
        open(notebook_path, "w").close()
        if state["fail"]:
            raise ValueError("bad prompt")
        return {}

    out = tmp_path / "out"
    problem = run_batch.load_problems(str(_problems(tmp_path)))[0]
    run_batch.run_one(problem, str(out), pipeline)
    state["fail"] = False
    run_batch.run_one(problem, str(out), pipeline)
    state["fail"] = True
    run_batch.run_one(problem, str(out), pipeline)
    assert seen == [False, False, False]
    rec = json.loads((out / "P_0000_v1" / "result.json").read_text(encoding="utf-8"))
    assert rec["attempt"] == 3 and [a["attempt"] for a in rec["attempts"]] == [1, 2]
    assert "bad prompt" in rec["attempts"][0]["error"] and rec["attempts"][1]["error"] is None
    assert set(rec["attempts"][0]) == {"attempt", "started_at", "error", "error_transient"}
