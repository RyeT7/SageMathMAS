import pytest

from evaluation import grade_answers as g


def test_normalise_and_split():
    assert g.norm_math("5/[sqrt(2)]") == "5/(sqrt(2))"
    assert g.norm_math("20953.38/[e^{      0.07*      5.00}]") == "20953.38/(e^(0.07*5.00))"
    assert g.norm_math("y(x) == x^2") == "x^2"
    assert g.split_top(g.norm_math("[1/2*sqrt(3), -1/2*sqrt(3)]")) == ["1/2*sqrt(3)", "-1/2*sqrt(3)"]
    assert g.split_top(g.norm_math("(0.866025, -0.866025)")) == ["0.866025", "-0.866025"]
    assert g.split_top("(6*4*x^3*y-6*y^4)*cos(6*x^4*y-6*x*y^4)") == ["(6*4*x^3*y-6*y^4)*cos(6*x^4*y-6*x*y^4)"]


def test_equation_equal_to_zero_matches_an_expression_key():
    # the problem prints "[ANS] = 0", so "(r+8)*(r-6) == 0" answers the blank "(r+8)*(r-6)"
    run = {"uid": "u", "expected_answers": ["(r+8)*(r-6)", "x^2-1=0"], "answer_types": ["EX", "EQ"],
           "answers": ["(r + 8)*(r - 6) == 0", "x^2 - 1 == 0"]}
    items, text = g.build_items([run])
    assert text["u#1"] == "correct"
    assert [i[0] for i in items] == ["u#2"]
    ineq = {"uid": "v", "expected_answers": ["x"], "answer_types": ["EX"], "answers": ["x<=0"]}
    assert g.build_items([ineq])[0][0][1] == ["x<=0"]


def test_recapture_rereads_answers_only_when_sagecell_was_down(tmp_path):
    import json
    import os
    down ="the notebook did not run to the end: Kernel execution failed after 2 attempts: Read timed out."
    runs = [{"uid": "down", "answers": None, "answers_error": down},
            {"uid": "crash", "answers": None, "answers_error": "the notebook did not run to the end: NameError: x"},
            {"uid": "still", "answers": None, "answers_error": down}]
    for r in runs:
        (tmp_path / r["uid"]).mkdir()
        (tmp_path / r["uid"] / "notebook.ipynb").write_text("{}", encoding="utf-8")
    replies = {"down": {"answers": ["20"], "error": None}, "still": {"answers": None, "error": down}}
    called = []
    capture = lambda path: called.append(path) or replies[os.path.basename(os.path.dirname(path))]
    assert g.recapture(str(tmp_path), runs, capture) == ["still"]
    assert len(called) == 2 and runs[0]["answers"] == ["20"] and runs[1]["answers"] is None
    saved = json.loads((tmp_path / "down" / "result.json").read_text(encoding="utf-8"))
    assert saved["answers"] == ["20"] and saved["answers_recaptured"] and not (tmp_path / "crash" / "result.json").exists()


def test_text_answers():
    opts = ["at one point", "in a circle", "nowhere"]
    assert g.text_verdict("one point", "at one point", "MCS", opts) == "correct"
    assert g.text_verdict("B", "in a circle", "MCS", opts) == "correct"
    assert g.text_verdict("nowhere", "in a circle", "MCS", opts) == "wrong"
    assert g.text_verdict("True", "T", "TF", []) == "correct"


def test_reworded_choices_from_the_sample_run():
    solutions = ["Unique Solution", "Infinite Solutions", "No Solution"]
    assert g.text_verdict("infinitely many solutions", "INFINITE SOLUTIONS", "MCS", solutions) == "correct"
    assert g.text_verdict("no solutions at all", "INFINITE SOLUTIONS", "MCS", solutions) == "wrong"
    assert g.text_verdict("+infinity", "PINF", "MCS", ["MINF", "PINF"]) == "correct"
    assert g.text_verdict("-infinity", "PINF", "MCS", ["MINF", "PINF"]) == "wrong"
    density = ["is a joint density function", "is not a joint density function"]
    assert g.text_verdict("Yes", "is a joint density function", "MCS", density) == "correct"
    assert g.text_verdict("No", "is a joint density function", "MCS", density) == "wrong"
    assert g.text_verdict("False as stated", "False", "TF", ["True", "False"]) == "correct"
    assert g.text_verdict("True, but only sometimes", "False", "TF", ["True", "False"]) == "wrong"
    hessian = ["The critical point is a local maximum", "The critical point is a saddle point",
               "The discriminant doesn't tell us anything"]
    assert g.resolve_choice("The discriminant doesn", hessian) == hessian[2]
    assert g.text_verdict("negative direction", "Decreasing", "MCS", ["Increasing", "Decreasing"]) == "wrong"


def test_vector_notation_is_turned_into_components():
    assert g.vector_form("-200i+j-200k") == "-200*_vi+_vj-200*_vk"
    assert g.vector_form("(3*x+y^3)i+x^2*yj") == "(3*x+y^3)*_vi+x^2*y*_vj"
    assert g.vector_form("2*pi") is None and g.vector_form("k^2+1") is None and g.vector_form("sin(x)") is None
    assert g.vector_parts("(-200,1,-200)", "-200i+j-200k") == (["-200", "1", "-200"], ["__VEC__", "-200*_vi+_vj-200*_vk"])
    assert g.vector_parts("x+1", "y") is None
    assert g.vector_parts(g.norm_math("49*(e^(-1/5*k*t)-1)/k+77*e^(-1/5*k*t)"),
                          g.norm_math("-5*9.8/k+(77+5*9.8/k)*exp(-k*t/5)")) is None


def test_grade_with_fake_runner():
    runs = [{"uid": "P_v1", "subject": "S", "topic": "T", "expected_answers": ["2", "x^2", "inf", "T"],
             "answers": ["2", "x*x", "oo", "False"], "answer_types": ["NV", "EX", "NV", "TF"],
             "options": [[], [], [], []], "error": None}]
    seen = []

    def runner(script):
        seen.append(script)
        mark = script.split("_MARK = ")[1].splitlines()[0].strip("'\"")
        return mark + '["P_v1#2", "correct", ""]\n', ""

    rows = g.grade(runs, runner=runner)
    verdicts = [b["verdict"] for b in rows[0]["blanks"]]
    assert verdicts == ["correct", "correct", "correct", "wrong"]
    assert rows[0]["n_correct"] == 3 and not rows[0]["all_correct"] and len(seen) == 1


def _runs():
    return [{"uid": "P_v1", "subject": "S", "topic": "T", "expected_answers": ["x^2"], "answers": ["x*x"],
             "answer_types": ["EX"], "options": [[]], "error": None}]


def _mark(script):
    return script.split("_MARK = ")[1].splitlines()[0].strip("'\"")


def test_grade_retries_a_chunk_while_sagecell_is_down_then_succeeds():
    down = RuntimeError(f"{g.SAGECELL_DOWN} after 3 attempts: boom")
    queue, waits = [down, ("", f"{g.SAGECELL_DOWN}: no kernel"), (f"{g.SAGECELL_DOWN}\n", "")], []

    def runner(script):
        if queue:
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return _mark(script) + '["P_v1#1", "correct", ""]\n', ""

    rows = g.grade(_runs(), runner=runner, sleep=waits.append)
    assert rows[0]["blanks"][0]["verdict"] == "correct" and len(waits) == 3
    assert waits == sorted(waits) and max(waits) <= 600 + 1


def test_grade_backoff_is_capped_at_600_seconds():
    calls, waits = [], []

    def runner(script):
        calls.append(1)
        if len(calls) < 12:
            raise RuntimeError(g.SAGECELL_DOWN)
        return _mark(script) + '["P_v1#1", "correct", ""]\n', ""

    g.grade(_runs(), runner=runner, sleep=waits.append)
    assert len(waits) == 11 and 600 <= max(waits) <= 601


def test_grade_gives_unparsed_after_three_retries_when_grader_prints_nothing():
    calls, waits = [], []

    def runner(script):
        calls.append(1)
        return "", ""

    rows = g.grade(_runs(), runner=runner, sleep=waits.append)
    assert rows[0]["blanks"][0]["verdict"] == "unparsed" and rows[0]["blanks"][0]["detail"] == "no grader output"
    assert len(calls) == 4


def test_grade_other_runner_errors_propagate():
    def runner(script):
        raise ValueError("bug")

    with pytest.raises(ValueError):
        g.grade(_runs(), runner=runner, sleep=lambda s: None)
