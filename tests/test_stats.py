import csv
import json

import dotenv
import nbformat
import pytest
from nbformat.v4 import new_markdown_cell, new_notebook

from evaluation import judge, stats
from evaluation.grade_tolerant import SAGECELL_DOWN

CRASH = "the notebook did not run to the end: NameError: x"


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    # no real .env, and no default problems file from the repo
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o")
    monkeypatch.chdir(tmp_path)


def _jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _scores(value):
    return {"scores": {n: {"score": value} for n in judge.CRITERIA}, "error": None}


def _condition(root, labels, score, tags=("g", "h"), tokens=100):
    """labels: correct / wrong / crash (notebook code crashed, graded wrong)."""
    grades = []
    for i, label in enumerate(labels):
        uid = f"u{i}"
        ok = label == "correct"
        _json(root / uid / "result.json", {
            "uid": uid, "subject": "Algebra", "math_verdict": "verified" if ok else "incorrect",
            "technical_status": "technical_approved" if ok else "rejected", "technical_iterations": 1,
            "pedagogical_iterations": 0, "duration_s": 10.0, "usage": {"total_tokens": tokens}, "error": None,
            "answers": None if label == "crash" else {}, "answers_error": CRASH if label == "crash" else None})
        grades.append({"uid": uid, "subject": "Algebra", "all_correct": ok, "n_blanks": 2, "n_correct": 2 if ok else 1,
                       "blanks": [{"verdict": "correct"}, {"verdict": "correct" if ok else "unparsed"}]})
        for tag in tags:
            _json(root / uid / f"judge_{tag}.json", _scores(score - (i % 2)))
    _jsonl(root / "grades_tolerant.jsonl", grades)


def _table(out, name):
    with open(out / f"{name}.csv", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _run(tmp_path, *conditions, extra=()):
    out = tmp_path / "stats"
    spec = ",".join(f"{c.upper()}={tmp_path / c}" for c in conditions)
    assert stats.main(["--conditions", spec, "--out", str(out), *extra]) == 0
    return out, (out / "results.md").read_text(encoding="utf-8")


def _edit_result(root, uid, **changes):
    path = root / uid / "result.json"
    _json(path, dict(json.loads(path.read_text(encoding="utf-8")), **changes))


def test_end_to_end(tmp_path):
    _condition(tmp_path / "p", ["correct", "correct", "correct", "wrong"], 5)
    _condition(tmp_path / "b", ["correct", "wrong", "crash", "wrong"], 3, tokens=50)
    out, text = _run(tmp_path, "p", "b", extra=("--judges", "g,h"))

    p, b = _table(out, "correctness")
    assert (p["n"], p["correct"], p["accuracy"], p["blank_accuracy"], p["unparsed_blanks"], p["notebook_crashed"]) == \
        ("4", "3", "0.750", "0.875", "1", "0")
    assert (b["accuracy"], b["blank_accuracy"], b["unparsed_blanks"], b["notebook_crashed"]) == \
        ("0.250", "0.625", "3", "1")
    pair, = _table(out, "paired")
    assert (pair["comparison"], pair["both_correct"], pair["ref_only"], pair["other_only"], pair["both_wrong"]) == \
        ("P vs B", "1", "2", "0", "1")
    assert _table(out, "judge_means")[0]["overall"] == "4.500"
    eff = {r["condition"]: r for r in _table(out, "efficiency")}
    assert eff["P"]["tokens_median"] == "100.000" and eff["B"]["tokens_per_correct"] == "200.000"
    confusion = {(r["condition"], r["verifier"]): r for r in _table(out, "verifier_confusion")}
    assert confusion[("B", "verified")]["correct"] == "1" and confusion[("B", "incorrect")]["wrong"] == "3"
    assert _table(out, "accuracy_by_subject")[0] == {"subject": "Algebra", "P": "0.750 (4)", "B": "0.250 (4)"}
    assert "descriptive" in text.lower() and "matplotlib" in text
    for banned in ("p_holm", "ci_low", "icc", "kappa", "ambiguous"):
        assert banned not in text


def test_notebook_crash_is_wrong_not_a_gap(tmp_path):
    _condition(tmp_path / "p", ["crash", "correct"], 4)
    out, _ = _run(tmp_path, "p", extra=("--judges", "g,h"))
    row, = _table(out, "correctness")
    assert (row["n"], row["correct"], row["notebook_crashed"]) == ("2", "1", "1")


def test_paired_counts(tmp_path):
    _condition(tmp_path / "p", ["correct", "correct", "wrong", "wrong"], 4)
    _condition(tmp_path / "b", ["correct", "wrong", "correct", "wrong"], 4)
    out, _ = _run(tmp_path, "p", "b")
    pair, = _table(out, "paired")
    assert [pair[k] for k in ("n", "both_correct", "ref_only", "other_only", "both_wrong")] == ["4", "1", "1", "1", "1"]


def _gap(tmp_path, match, judges=()):
    with pytest.raises(SystemExit, match=match):
        _run(tmp_path, "p", extra=("--judges", ",".join(judges)) if judges else ())


def test_gate_missing_result(tmp_path):
    _condition(tmp_path / "p", ["correct", "correct"], 4)
    (tmp_path / "p" / "u1" / "result.json").unlink()
    _gap(tmp_path, "no result.json: u1")


def test_gate_run_error(tmp_path):
    _condition(tmp_path / "p", ["correct", "correct"], 4)
    _edit_result(tmp_path / "p", "u0", error="boom")
    _gap(tmp_path, "run error: u0")


def test_gate_sagecell_down(tmp_path):
    _condition(tmp_path / "p", ["correct", "correct"], 4)
    _edit_result(tmp_path / "p", "u1", answers=None, answers_error=f"{CRASH}: {SAGECELL_DOWN} after 2 attempts")
    _gap(tmp_path, "SageCell down: u1")


def test_gate_missing_grade(tmp_path):
    _condition(tmp_path / "p", ["correct", "correct"], 4)
    (tmp_path / "p" / "grades_tolerant.jsonl").unlink()
    _gap(tmp_path, "not graded: u0, u1")


def test_gate_judge_missing_or_failed(tmp_path):
    _condition(tmp_path / "p", ["correct", "correct"], 4)
    (tmp_path / "p" / "u0" / "judge_h.json").unlink()
    _json(tmp_path / "p" / "u1" / "judge_g.json", {"error": "quota"})
    _gap(tmp_path, "judge h missing or failed: u0.*judge g missing or failed: u1", judges=("g", "h"))


@pytest.mark.parametrize("default", [False, True])
def test_problems_file_sets_the_universe(tmp_path, default):
    _condition(tmp_path / "p", ["correct", "correct"], 4)
    path = tmp_path / ("test_data/test_data_sample" if default else "other") / "problems.jsonl"
    _jsonl(path, [{"uid": u, "subject": "Algebra", "n_blanks": 2} for u in ("u0", "u1", "u2")])
    with pytest.raises(SystemExit, match="no result.json: u2"):
        _run(tmp_path, "p", extra=() if default else ("--problems", str(path)))


def test_without_problems_file_the_universe_is_every_seen_uid(tmp_path):
    _condition(tmp_path / "p", ["correct", "correct"], 4)
    _condition(tmp_path / "b", ["correct"], 4)
    with pytest.raises(SystemExit, match="no result.json: u1"):
        _run(tmp_path, "p", "b")


def test_reference_must_be_a_condition(tmp_path):
    _condition(tmp_path / "p", ["correct"], 4)
    with pytest.raises(SystemExit, match="--reference Z"):
        _run(tmp_path, "p", extra=("--reference", "Z"))


def test_judge_by_judge_and_agreement(tmp_path):
    _condition(tmp_path / "p", ["correct", "correct"], 4, tags=())
    _condition(tmp_path / "b", ["correct", "correct"], 4, tags=())
    for root, scores in (("p", {"u0": (5, 4), "u1": (5, 2)}), ("b", {"u0": (3, 3), "u1": (4, 2)})):
        for uid, (g, h) in scores.items():
            _json(tmp_path / root / uid / "judge_g.json", _scores(g))
            _json(tmp_path / root / uid / "judge_h.json", _scores(h))
    out, _ = _run(tmp_path, "p", "b", extra=("--judges", "g,h"))
    by_judge = {r["condition"]: r for r in _table(out, "judge_by_judge")}
    assert (by_judge["P"]["g"], by_judge["P"]["h"], by_judge["P"]["all"]) == ("5.000", "3.000", "4.000")
    assert (by_judge["B"]["g"], by_judge["B"]["h"], by_judge["B"]["all"]) == ("3.500", "2.500", "3.000")
    overall = _table(out, "judge_agreement")[-1]
    assert (overall["criterion"], overall["lessons"], overall["judges"], overall["within_1"]) == \
        ("overall", "4", "2", "0.500")


def test_agreement_needs_two_judges(tmp_path):
    _condition(tmp_path / "p", ["correct"], 4, tags=("g",))
    out, text = _run(tmp_path, "p", extra=("--judges", "g"))
    assert "judge_agreement: not available" in text


def test_structure_pass_rate(tmp_path, monkeypatch):
    import main
    for name in ("p", "b"):
        _condition(tmp_path / name, ["correct", "correct"], 4)
        for uid, source in (("u0", "good"), ("u1", "bad")):
            nbformat.write(new_notebook(cells=[new_markdown_cell(source)]), str(tmp_path / name / uid / "notebook.ipynb"))
    for uid in ("u0", "u1"):
        _edit_result(tmp_path / "b", uid, system="baseline_k5")
    monkeypatch.setattr(main, "check_structure",
                        lambda nb, outputs_embedded=True: [] if nb.cells[0].source == "good" else ["summary_missing"])
    out, _ = _run(tmp_path, "p", "b")
    assert [r["structure_pass_rate"] for r in _table(out, "efficiency")] == ["0.500", "-"]
