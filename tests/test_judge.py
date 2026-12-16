import json
import types

import dotenv
import nbformat
import pytest
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook, new_output

from evaluation import judge


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o")
    monkeypatch.setenv("JUDGE_MODEL", "judge-x")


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
    run = {"uid": uid, "system": system, "subject": "S", "question": "find x [ANS]"}
    (d / "result.json").write_text(json.dumps(run), encoding="utf-8")
    return d, run


def test_render_and_prompt(tmp_path):
    d, run = _run_dir(tmp_path, "P_v1")
    text = judge.render_notebook(str(d / "notebook.ipynb"))
    assert "role" not in text and "--- cell 0 | markdown ---" in text
    assert "[rendered markdown] **x:** $1$" in text
    assert "[figure] [a rendered figure]" in text and "[printed text] raw 1" in text
    prompt = judge.judge_prompt(run["question"], text)
    from main_v4 import AUDIENCE
    assert all(f'"{n}"' in prompt for n in judge.CRITERIA) and AUDIENCE in prompt
    assert "education level" not in prompt


def test_render_shows_crashed_cells(tmp_path):
    nb = new_notebook()
    bad = new_code_cell("y = x + 1")
    bad.outputs = [new_output("error", ename="NameError", evalue="name 'x' is not defined", traceback=["tb"])]
    nb.cells = [bad, new_code_cell("show_step('y', y)")]
    nbformat.write(nb, str(tmp_path / "nb.ipynb"))
    text = judge.render_notebook(str(tmp_path / "nb.ipynb"))
    assert "[error] NameError: name 'x' is not defined" in text
    assert text.endswith("Output: (none)")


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


def _reply_client(*replies):
    queue = list(replies)

    def create(model, messages):
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=item))],
                                     usage=None)

    return types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))


def test_tag_writes_separate_files_and_retries_rate_limit(tmp_path, monkeypatch):
    monkeypatch.setattr("evaluation.retry.wait_seconds", lambda exc, attempt, cap=120.0: 0)
    pipe, base = tmp_path / "pipe", tmp_path / "base"
    _run_dir(pipe, "P_v1")
    _run_dir(base, "P_v1", "baseline")
    limited = Exception("slow down")
    limited.status_code = 429
    judge.main(["--out", str(base), "--tag", "g"], client=_reply_client(json.dumps(_scores(2))))
    client = _reply_client(limited, limited, limited, json.dumps(_scores(4)))
    assert judge.main(["--out", str(pipe), "--tag", "g", "--against", str(base)], client=client) == 0
    assert not (pipe / "P_v1" / "judge.json").exists() and not (pipe / "judge_report.txt").exists()
    assert judge.load_judgements(str(pipe), "g")[0]["mean"] == 4 and judge.load_judgements(str(pipe)) == []
    assert "+2.00" in (pipe / "judge_report_g.txt").read_text(encoding="utf-8")


def test_error_rows_are_judged_again_without_redo(tmp_path):
    pipe = tmp_path / "pipe"
    _run_dir(pipe, "P_v1")
    assert judge.main(["--out", str(pipe), "--tag", "g"],
                      client=_reply_client(ValueError("bad"), ValueError("bad"))) == 2
    rec = judge.load_judgements(str(pipe), "g")[0]
    assert rec["error"] and rec["error_transient"] is False
    assert judge.main(["--out", str(pipe), "--tag", "g"], client=_reply_client(json.dumps(_scores(3)))) == 0
    assert judge.load_judgements(str(pipe), "g")[0]["mean"] == 3


def test_exit_code_1_when_only_transient_errors_remain(tmp_path, monkeypatch):
    monkeypatch.setattr("evaluation.retry.wait_seconds", lambda exc, attempt, cap=120.0: 0)
    pipe = tmp_path / "pipe"
    _run_dir(pipe, "P_v1")
    down = Exception("503")
    down.status_code = 503
    assert judge.main(["--out", str(pipe)], client=_reply_client(*[down] * 12)) == 1
    assert judge.load_judgements(str(pipe))[0]["error_transient"] is True
    assert judge.main(["--out", str(pipe)], client=_reply_client("not json", "not json")) == 2


def test_missing_notebook_is_a_non_transient_error(tmp_path):
    d, _ = _run_dir(tmp_path / "pipe", "P_v1")
    (d / "notebook.ipynb").unlink()
    assert judge.main(["--out", str(tmp_path / "pipe")], client=_reply_client()) == 2


@pytest.mark.parametrize("model", ["", "openai/gpt-4o"])
def test_refuses_self_judge_unless_allowed(tmp_path, monkeypatch, capsys, model):
    monkeypatch.setenv("JUDGE_MODEL", model)
    _run_dir(tmp_path, "P_v1")
    with pytest.raises(SystemExit) as e:
        judge.main(["--out", str(tmp_path)], client=_reply_client())
    assert e.value.code != 0 and "--allow-self-judge" in capsys.readouterr().err
    assert judge.main(["--out", str(tmp_path), "--allow-self-judge"],
                      client=_reply_client(json.dumps(_scores()))) == 0
    assert judge.load_judgements(str(tmp_path))[0]["judge_is_generator_model"] is True


def test_judge_profile_selects_its_own_settings(monkeypatch):
    monkeypatch.setenv("OPENAI_MODEL", "gen")
    monkeypatch.setenv("JUDGE_MODEL", "default-judge")
    monkeypatch.setenv("JUDGE_GROK_MODEL", "grok-x")
    monkeypatch.setenv("JUDGE_GROK_BASE_URL", "http://grok")
    assert judge.judge_model() == ("default-judge", False)
    monkeypatch.setenv("JUDGE_PROFILE", "grok")
    assert judge.judge_model() == ("grok-x", False)
    assert judge.judge_env("BASE_URL") == "http://grok"
    monkeypatch.setenv("JUDGE_GROK_MODEL", "gen")
    assert judge.self_judge_error()


def test_stream_option_joins_chunks(monkeypatch):
    chunk = lambda t: types.SimpleNamespace(choices=[types.SimpleNamespace(delta=types.SimpleNamespace(content=t))])
    seen = {}

    def create(**kw):
        seen.update(kw)
        return iter([types.SimpleNamespace(choices=[]), chunk("ab"), chunk(None), chunk("c")])

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    monkeypatch.setenv("JUDGE_STREAM", "1")
    assert judge._complete(client, "m", []).choices[0].message.content == "abc" and seen["stream"] is True


def test_workers_judge_all_and_keep_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("JUDGE_GLM_MODEL", "other")
    for uid in ("a_v1", "b_v1", "c_v1"):
        _run_dir(tmp_path, uid)
    assert judge.main(["--out", str(tmp_path), "--tag", "glm", "--profile", "GLM", "--workers", "3", "--max-images", "0"],
                      client=_reply_client(*[json.dumps(_scores())] * 3)) == 0
    rows = judge.load_judgements(str(tmp_path), "glm")
    assert sorted(r["uid"] for r in rows) == ["a_v1", "b_v1", "c_v1"] and {r["judge_model"] for r in rows} == {"other"}
    # --profile is for that call only; a leftover value would make later in-process callers use the GLM settings
    assert judge.judge_env("MODEL") == "judge-x"
