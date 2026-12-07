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
