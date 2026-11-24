from evaluation import grade_answers as g


def test_normalise_and_split():
    assert g.norm_math("5/[sqrt(2)]") == "5/(sqrt(2))"
    assert g.norm_math("20953.38/[e^{      0.07*      5.00}]") == "20953.38/(e^(0.07*5.00))"
    assert g.norm_math("y(x) == x^2") == "x^2"
    assert g.split_top(g.norm_math("[1/2*sqrt(3), -1/2*sqrt(3)]")) == ["1/2*sqrt(3)", "-1/2*sqrt(3)"]
    assert g.split_top(g.norm_math("(0.866025, -0.866025)")) == ["0.866025", "-0.866025"]
    assert g.split_top("(6*4*x^3*y-6*y^4)*cos(6*x^4*y-6*x*y^4)") == ["(6*4*x^3*y-6*y^4)*cos(6*x^4*y-6*x*y^4)"]


def test_text_answers():
    opts = ["at one point", "in a circle", "nowhere"]
    assert g.text_verdict("one point", "at one point", "MCS", opts) == "correct"
    assert g.text_verdict("B", "in a circle", "MCS", opts) == "correct"
    assert g.text_verdict("nowhere", "in a circle", "MCS", opts) == "wrong"
    assert g.text_verdict("True", "T", "TF", []) == "correct"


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
