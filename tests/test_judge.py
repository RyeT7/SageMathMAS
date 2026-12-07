import json
import types

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook, new_output

from evaluation import judge


def _scores(value=4):
    return {"scores": {n: {"score": value, "reason": "ok"} for n in judge.CRITERIA},
            "strengths": "clear", "weaknesses": "no practice question"}


def _run_dir(tmp_path, uid, system="pipeline"):
    d = tmp_path / uid
    d.mkdir(parents=True)
    nb = new_notebook()
    purpose = new_markdown_cell("# Lesson")
    purpose.metadata["mas_role"] = "purpose"
    code = new_code_cell("show_step('x', 1)\nplot(x).show()")
    code.outputs = [new_output("display_data", data={"text/markdown": "**x:** $1$", "text/plain": "x"}),
                    new_output("display_data", data={"image/png": "AAA", "text/plain": "<Figure>"}),
                    new_output("stream", name="stdout", text="raw 1\n")]
    nb.cells = [purpose, code]
    nbformat.write(nb, str(d / "notebook.ipynb"))
    run = {"uid": uid, "system": system, "subject": "S", "question": "find x [ANS]",
           "profile": {"education": "Undergraduate", "style": "Clear", "language": "English",
                       "detail_level": "Detailed"}}
    (d / "result.json").write_text(json.dumps(run), encoding="utf-8")
    return d, run


def test_render_and_prompt(tmp_path):
    d, run = _run_dir(tmp_path, "P_v1")
    text = judge.render_notebook(str(d / "notebook.ipynb"))
    assert "role purpose" in text and "[rendered markdown] **x:** $1$" in text
    assert "[figure] [a rendered figure]" in text and "[printed text] raw 1" in text
    prompt = judge.judge_prompt(run["question"], run["profile"], text)
    assert all(f'"{n}"' in prompt for n in judge.CRITERIA) and "education level Undergraduate" in prompt


def test_parse_scores_rejects_missing_or_out_of_range():
    scores, notes = judge.parse_scores(json.dumps(_scores()))
    assert scores["intuition"] == {"score": 4, "reason": "ok"} and notes["weaknesses"] == "no practice question"
    bad = _scores()
    bad["scores"]["summary"]["score"] = 7
    for raw in (json.dumps(bad), "{}", "not json"):
        try:
            judge.parse_scores(raw)
        except Exception:
            continue
        raise AssertionError(f"accepted {raw[:30]}")


def test_main_judges_resumes_and_compares(tmp_path, monkeypatch):
    monkeypatch.setenv("JUDGE_MODEL", "judge-x")
    replies = iter(["oops", json.dumps(_scores(4)), json.dumps(_scores(2))])
    sent = []

    def create(model, messages):
        sent.append(model)
        content = messages[-1]["content"]
        assert content[0]["type"] == "text" and content[1] == {"type": "text", "text": "Figure 1:"}
        assert content[2]["image_url"]["url"] == "data:image/png;base64,AAA"
        assert "[figure 1, attached as an image]" in content[0]["text"]
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(
            content=next(replies)))], usage=types.SimpleNamespace(prompt_tokens=10, completion_tokens=5))

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    pipe, base = tmp_path / "pipe", tmp_path / "base"
    _run_dir(pipe, "P_v1")
    _run_dir(base, "P_v1", "baseline")
    assert judge.main(["--out", str(pipe)], client=client) == 0
    rec = json.loads((pipe / "P_v1" / "judge.json").read_text(encoding="utf-8"))
    assert rec["mean"] == 4 and rec["judge_model"] == "judge-x" and not rec["judge_is_generator_model"]
    assert rec["figures"] == 1 and rec["figures_attached"] == 1
    assert judge.user_content("p", ["A", "B"], 0) == "p"
    assert judge.user_content("p", ["A", "B"], 1)[-1]["text"] == "(1 more figure(s) not attached.)"
    assert sent == ["judge-x", "judge-x"]
    judge.main(["--out", str(base)], client=client)
    judge.main(["--out", str(pipe), "--against", str(base)], client=client)
    assert len(sent) == 3
    report = (pipe / "judge_report.txt").read_text(encoding="utf-8")
    assert "overall                   4.00       2.00  +2.00" in report
