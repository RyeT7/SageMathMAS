import types

import pytest

from evaluation import answer_judge, grade_isolated


def test_parse_verdict_reads_json_inside_text():
    assert answer_judge.parse_verdict('ok {"equivalent": true, "reason": "same"}') == (True, "same")
    with pytest.raises(ValueError):
        answer_judge.parse_verdict('{"equivalent": "yes"}')


def test_majority_needs_two_of_three():
    assert answer_judge.majority([True, True, False])
    assert not answer_judge.majority([True, False, False])


def test_no_answer_blank_is_not_sent_to_the_judge():
    client = types.SimpleNamespace()  # any call on it would raise AttributeError
    row = answer_judge.judge_blank(client, "m", {"uid": "u", "blank": 1, "question": "q", "expected": "1", "got": None})
    assert row["equivalent"] is False and row["error"] is None


def test_merge_takes_rerun_rows_only_for_no_answer_lessons():
    crashed = {"uid": "a", "all_correct": False, "blanks": [{"verdict": "no_answer"}]}
    fine = {"uid": "b", "all_correct": True, "blanks": [{"verdict": "correct"}]}
    rerun = {"a": {"uid": "a", "all_correct": True, "blanks": [{"verdict": "correct"}]}}
    rows = grade_isolated.merge({"a": crashed, "b": fine}, rerun)
    assert [r["all_correct"] for r in rows] == [True, True]
    assert [r["isolated_rerun"] for r in rows] == [True, False]
    with pytest.raises(AssertionError):
        grade_isolated.merge({"a": crashed, "b": fine}, {})


def test_claude_backend_returns_result_text(monkeypatch):
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout='{"result": "{\\"equivalent\\": false, \\"reason\\": \\"r\\"}"}', stderr="")

    monkeypatch.setattr(answer_judge.subprocess, "run", fake_run)
    row = answer_judge.judge_blank(answer_judge.ClaudeCLI("sonnet"), "claude:sonnet",
                                   {"uid": "u", "blank": 1, "question": "q", "expected": "1", "got": "2"})
    assert row["equivalent"] is False and row["error"] is None
    assert calls[0][:4] == ["claude", "-p", "--model", "sonnet"] and "--tools" in calls[0]


def test_parse_verdict_survives_latex_backslash_in_reason():
    assert answer_judge.parse_verdict(r'{"equivalent": false, "reason": "key is \frac{1}{2}"}')[0] is False
