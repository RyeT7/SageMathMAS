import json
import types

import dotenv
import pytest

from evaluation import pairwise
from main_v4 import AUDIENCE
from tests.test_judge import _run_dir


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o")
    monkeypatch.setenv("JUDGE_MODEL", "judge-x")


def _client(replies, sent):
    replies = iter(replies)

    def create(model, messages):
        sent.append(messages[-1]["content"])
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(
            content=next(replies)))], usage=types.SimpleNamespace(prompt_tokens=10, completion_tokens=5))

    return types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))


def _win(w):
    return json.dumps({"winner": w, "reason": f"r{w}"})


def _dirs(tmp_path, uids):
    a, b = tmp_path / "a", tmp_path / "b"
    for uid in uids:
        _run_dir(a, uid)
        _run_dir(b, uid, "baseline")
    return a, b


def _rows(out):
    return [json.loads(line) for line in (out / "pairwise_j1.jsonl").read_text(encoding="utf-8").splitlines()]


def _argv(a, b, out, *extra):
    return ["--a", str(a), "--b", str(b), "--tag", "j1", "--out", str(out), *extra]


def test_swaps_order_maps_labels_and_resumes(tmp_path, capsys):
    a, b = _dirs(tmp_path, ["P1", "P2", "P3"])
    _run_dir(a, "only_in_a")
    out, sent = tmp_path / "res", []
    # P1: A both orders. P2: position 1 both orders (inconsistent). P3: tie after one unparsable reply.
    client = _client([_win("1"), _win("2"), _win("1"), _win("1"), "oops", _win("tie"), _win("tie")], sent)
    assert pairwise.main(_argv(a, b, out), client=client) == 0
    r1, r2, r3 = _rows(out)
    assert (r1["order_ab"], r1["order_ba"], r1["final"], r1["consistent"]) == ("A", "A", "A", True)
    assert (r2["order_ab"], r2["order_ba"], r2["final"], r2["consistent"]) == ("A", "B", "tie", False)
    assert (r3["final"], r3["consistent"], r3["error"]) == ("tie", True, None)
    assert r1["a_system"] == "pipeline" and r1["b_system"] == "baseline" and r1["judge_model"] == "judge-x"
    assert r1["usage"] == {"prompt_tokens": 20, "completion_tokens": 10}
    assert r3["usage"] == {"prompt_tokens": 30, "completion_tokens": 15}
    assert (r1["reason_ab"], r1["reason_ba"], r1["a_dir"], r1["b_dir"]) == ("r1", "r2", str(a), str(b))
    assert all(isinstance(s, str) and "find x [ANS]" in s and "baseline" not in s for s in sent)
    assert all(AUDIENCE in s and "education level" not in s for s in sent)
    assert "wins A: 1, wins B: 0, ties: 2" in capsys.readouterr().out

    assert pairwise.main(_argv(a, b, out), client=_client([], sent)) == 0
    assert pairwise.main(_argv(a, b, out, "--redo", "--uids", "P2"), client=_client([_win("2"), _win("1")], sent)) == 0
    assert [(r["uid"], r["final"]) for r in _rows(out)] == [("P1", "A"), ("P2", "B"), ("P3", "tie")]


def test_failed_call_is_recorded_not_counted_as_tie(tmp_path):
    a, b = _dirs(tmp_path, ["P1"])
    out = tmp_path / "res"
    pairwise.main(_argv(a, b, out), client=_client(["x", "y"], []))
    row, = _rows(out)
    assert row["error"] and row["final"] is None and row["consistent"] is False


def test_error_rows_are_retried_and_replaced(tmp_path):
    a, b = _dirs(tmp_path, ["P1", "P2"])
    out = tmp_path / "res"
    pairwise.main(_argv(a, b, out), client=_client(["x", "y", _win("1"), _win("2")], []))
    sent = []
    pairwise.main(_argv(a, b, out), client=_client([_win("2"), _win("1")], sent))
    assert len(sent) == 2
    assert [(r["uid"], r["final"], r["error"]) for r in _rows(out)] == [("P1", "B", None), ("P2", "A", None)]


def test_refuses_self_judge_and_mixed_folders(tmp_path, monkeypatch):
    a, b = _dirs(tmp_path, ["P1"])
    out = tmp_path / "res"
    monkeypatch.setenv("JUDGE_MODEL", "openai/gpt-4o")
    with pytest.raises(SystemExit) as e:
        pairwise.main(_argv(a, b, out), client=_client([], []))
    assert e.value.code != 0
    assert pairwise.main(_argv(a, b, out, "--allow-self-judge"), client=_client([_win("1"), _win("2")], [])) == 0
    with pytest.raises(SystemExit) as e:
        pairwise.main(_argv(b, a, out, "--allow-self-judge"), client=_client([], []))
    assert e.value.code != 0


def test_stream_option_is_used(tmp_path, monkeypatch):
    # a slow judge streams so the client timeout does not cut off and retry a long answer
    a, b = _dirs(tmp_path, ["P1"])
    replies, seen = iter([_win("1"), _win("2")]), []
    chunk = lambda t: types.SimpleNamespace(choices=[types.SimpleNamespace(delta=types.SimpleNamespace(content=t))])

    def create(**kw):
        seen.append(kw.get("stream"))
        return iter([chunk(next(replies))])

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    monkeypatch.setenv("JUDGE_STREAM", "1")
    assert pairwise.main(_argv(a, b, tmp_path / "res"), client=client) == 0
    assert seen == [True, True] and _rows(tmp_path / "res")[0]["final"] == "A"
