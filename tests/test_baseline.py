import types

import nbformat

from evaluation import baseline


def test_markdown_to_cells_splits_sage_blocks_and_keeps_other_fences():
    text = ("## Step 1\nDifferentiate.\n\n```sage\nvar('x')\nd = diff(x^2, x)\n```\n\nIn short:\n"
            "```text\nnot code\n```\n\n```python\nANSWERS = [d]\n```\nDone.")
    cells = baseline.markdown_to_cells(text)
    assert [c.cell_type for c in cells] == ["markdown", "code", "markdown", "code", "markdown"]
    assert cells[1].source == "var('x')\nd = diff(x^2, x)"
    assert "not code" in cells[2].source
    assert cells[3].source == "ANSWERS = [d]" and cells[4].source == "Done."


def test_baseline_status_and_claim_loading(tmp_path):
    assert baseline.baseline_status(None, 2, "verified") == "accepted"
    assert baseline.baseline_status(None, 2, "unverifiable") == "accepted"
    assert baseline.baseline_status("ANSWERS is not defined", 2, "verified") == "rejected"
    assert baseline.baseline_status(None, 1, "format_error") == "rejected"
    (tmp_path / "P_v1").mkdir()
    (tmp_path / "P_v1" / "result.json").write_text('{"formal_claim": {"kind": "equality"}}', encoding="utf-8")
    (tmp_path / "Q_v1").mkdir()
    (tmp_path / "Q_v1" / "result.json").write_text('{"formal_claim": null}', encoding="utf-8")
    assert baseline.load_claim(str(tmp_path), "P_v1") == {"kind": "equality"}
    assert baseline.load_claim(str(tmp_path), "Q_v1") is None
    assert baseline.load_claim(str(tmp_path), "missing") is None


def test_run_baseline_writes_notebook_and_captures_answers(tmp_path, monkeypatch):
    sent = {}
    reply = "Solve it.\n\n```sage\nANSWERS = [2, 3]\n```\n"
    usage = types.SimpleNamespace(prompt_tokens=50, completion_tokens=20, total_tokens=70,
                                  prompt_tokens_details=types.SimpleNamespace(cached_tokens=10),
                                  completion_tokens_details=types.SimpleNamespace(reasoning_tokens=5))

    def create(model, messages):
        sent.update(model=model, prompt=messages[-1]["content"])
        return types.SimpleNamespace(usage=usage, choices=[
            types.SimpleNamespace(message=types.SimpleNamespace(content=reply))])

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    monkeypatch.setattr(baseline, "_client", lambda: client)
    monkeypatch.setattr(baseline.main, "embed_notebook_outputs", lambda path: "embedded")
    monkeypatch.setattr(baseline.main, "capture_answers", lambda path: {"answers": ["2", "3"], "error": None})

    verified = []
    monkeypatch.setattr(baseline.main, "select_runner", lambda: "runner")
    monkeypatch.setattr(baseline.main, "verify", lambda claim, code, runner: verified.append((claim, code, runner))
                        or types.SimpleNamespace(status="incorrect", p_correct=0.001))

    path = tmp_path / "run" / "notebook.ipynb"
    claim = {"kind": "solution_set", "answer_format": "a list of values"}
    result = baseline.run_baseline("x+1=[ANS], y=[ANS]", str(path), 2, claim=claim)

    assert sent["model"] == baseline.main.OPENAI_MODEL.removeprefix("openai/")
    assert "exactly 2 entries" in sent["prompt"] and baseline.main.AUDIENCE in sent["prompt"]
    assert "education level" not in sent["prompt"]
    assert "FINAL_ANSWER, which must be a list of values" in sent["prompt"]
    assert verified[0][0] is claim and "ANSWERS = [2, 3]" in verified[0][1] and verified[0][2] == "runner"
    assert result["math_verdict"] == "incorrect" and result["technical_status"] == "rejected"
    nb = nbformat.read(str(path), as_version=4)
    assert nb.cells[0].source == baseline.main.problem_statement_markdown("x+1=[ANS], y=[ANS]")
    # same setup cell as the pipeline, so display(Math(...)) works in both
    assert nb.cells[1].source == baseline.main.SETUP_CODE and "already imports" in sent["prompt"]
    assert [c.cell_type for c in nb.cells] == ["markdown", "code", "markdown", "code"]
    assert result["answers"] == ["2", "3"] and result["system"] == "baseline"
    assert result["usage"] == {"prompt_tokens": 50, "cached_prompt_tokens": 10, "completion_tokens": 20,
                               "reasoning_tokens": 5, "total_tokens": 70, "successful_requests": 1}


def test_prompt_includes_sagemath_rules():
    assert baseline.main.SAGEMATH_RULES in baseline.baseline_prompt("x=[ANS]", 1)


def _repair_setup(monkeypatch, crashes):
    """Fake client replying once per call; round i crashes in cell 1 when crashes[i] is true."""
    sent, state = [], {"calls": 0}
    usage = types.SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)

    def create(model, messages):
        sent.append([dict(m) for m in messages])
        state["calls"] += 1
        return types.SimpleNamespace(usage=usage, choices=[types.SimpleNamespace(
            message=types.SimpleNamespace(content=f"Try {state['calls']}.\n\n```sage\nANSWERS = [1]\n```\n"))])

    def embed(path):
        if crashes[state["calls"] - 1]:
            nb = nbformat.read(path, as_version=4)
            nb.cells[-1].outputs = [nbformat.v4.new_output(
                "error", ename="NameError", evalue="name 'q' is not defined", traceback=[])]
            nbformat.write(nb, path)
        return "embedded"

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    mv = baseline.main
    monkeypatch.setattr(mv, "embed_notebook_outputs", embed)
    monkeypatch.setattr(mv, "capture_answers", lambda path: {"answers": ["1"], "error": None})
    monkeypatch.setattr(mv, "select_runner", lambda: "runner")
    monkeypatch.setattr(mv, "notebook_code", lambda path: "code")
    monkeypatch.setattr(mv, "verify", lambda claim, code, runner: types.SimpleNamespace(
        status="verified", p_correct=0.9))
    return client, sent


def test_run_repair_stops_once_clean(tmp_path, monkeypatch):
    client, sent = _repair_setup(monkeypatch, [True, False])
    result = baseline.run_repair("x=[ANS]", str(tmp_path / "nb.ipynb"), 1, claim={"kind": "k"}, client=client)
    assert len(sent) == 2 and result["repair_rounds"] == 1 and result["system"] == "repair"
    assert [m["role"] for m in sent[1]] == ["system", "user", "assistant", "user"]
    fix = sent[1][-1]["content"]
    assert "Code cell 3 crashed with NameError: name 'q' is not defined" in fix and "ANSWERS = [1]" in fix
    assert result["repair_history"][0]["round"] == 1 and result["technical_status"] == "accepted"
    assert result["usage"]["successful_requests"] == 2 and result["usage"]["total_tokens"] == 30


def test_run_repair_gives_up_after_max_repairs(tmp_path, monkeypatch):
    client, sent = _repair_setup(monkeypatch, [True] * 10)
    result = baseline.run_repair("x=[ANS]", str(tmp_path / "nb.ipynb"), 1, max_repairs=2, client=client)
    assert len(sent) == 3 and result["repair_rounds"] == 2 and len(result["repair_history"]) == 2
    assert result["usage"]["successful_requests"] == 3


def test_streamed_completion_joins_chunks_and_keeps_usage(monkeypatch):
    usage = types.SimpleNamespace(prompt_tokens=7, completion_tokens=3, total_tokens=10)
    seen = {}

    def chunk(text=None, usage=None):
        choices = [types.SimpleNamespace(delta=types.SimpleNamespace(content=text))] if text is not None else []
        return types.SimpleNamespace(choices=choices, usage=usage)

    def create(model, messages, **kwargs):
        seen.update(kwargs)
        return iter([chunk("Hel"), chunk(None), chunk("lo"), chunk(usage=usage)])

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    monkeypatch.setenv("OPENAI_STREAM", "1")
    reply, response = baseline._complete(client, "m", [])
    assert reply == "Hello" and seen["stream"] is True
    assert baseline._usage(response)["total_tokens"] == 10


def test_request_past_deadline_is_a_transient_timeout(monkeypatch):
    import time
    from evaluation.retry import is_transient

    def create(model, messages, **kwargs):
        time.sleep(2)

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    monkeypatch.setenv("OPENAI_DEADLINE", "0.2")
    try:
        baseline._complete(client, "m", [])
    except TimeoutError as exc:
        assert is_transient(exc)
    else:
        raise AssertionError("no timeout")
