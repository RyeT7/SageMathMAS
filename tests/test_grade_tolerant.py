from evaluation import grade_tolerant as t


def test_equation_split():
    assert t.equation("(y+7)^2==x+16") == "((y+7)^2)-(x+16)"
    assert t.equation("7*x+18*y+z=-29") == "(7*x+18*y+z)-(-29)"
    assert t.equation("x<=3") is None
    assert t.equation("f(x=1)") is None


def test_notation_and_differential():
    assert t.norm("acos(0.801784)") == "arccos(0.801784)"
    assert t.norm("6*t^5 dt") == "6*t^5"
    assert t.norm("263^{\\frac{1}{3}}") == "263^(((1)/(3)))"
    assert t.norm_keep("x = 1*(y+3)^2") == "x=1*(y+3)^2"


def test_piecewise_branch_at_one():
    sage = "piecewise(t|-->0 on (-oo, 0), t|-->(e^(7/10*t) - 1)*e^(-7/10*t) on (0, +oo); t)"
    assert t.piecewise_branch(sage) == "(e^(7/10*t) - 1)*e^(-7/10*t)"
    latex = "\\begin{cases}0,&t<0,\\\\1-e^{-7t/10},&t\\geq 0.\\end{cases}"
    assert t.piecewise_branch(latex) == "1-e^(-7*t/10)"
    assert t.piecewise_branch("(0, t < 0, -e^(-7/10*t) + 1, t >= 0)") == "-e^(-7/10*t)+1"
    floor = "piecewise(t|-->floor(2/t - 5) on (0, 2/5), t|-->0 on (2/5, +oo); t)"
    assert t.piecewise_branch(floor) == "0"


def test_choice_letters():
    assert t.choice_text("\\text{B. unstable}", "B") == "B"
    assert t.choice_text("A and C", "AC") == "A,C"
    assert t.text_correct("A and C", "AC", "MCM", [], None) == "T4"
    assert t.text_correct("monotone nonincreasing", "monotone decreasing", "MCS", [],
                          {"keys": ["monotone nonincreasing"]}) == "key correction"
    assert t.text_correct("cannot be determined", "monotone decreasing", "MCS", [],
                          {"keys": ["monotone nonincreasing"]}) is None


def test_constants_logs_rounding_empty():
    assert t.zero_constants("sin(x)", "sin(x)+C", set()) == ["C"]
    assert t.zero_constants("c*t+4", "c*t+4", set()) == []
    assert t.zero_constants("a*t", "c*t+4", set()) == []
    assert t.declared_constants("y= (you must use k as your constant)") == {"k"}
    assert t.log_abs("-log(y-8)") == "-log(abs(y-8))"
    assert t.log_abs("-(log(abs(y-8)))") == "-(log(abs(y-8)))"
    assert abs(t.rounding_tol("to three decimal places") - 0.0005) < 1e-9
    assert t.empty_correct("{}", "none") and not t.empty_correct("{1}", "none")


def test_order_groups_and_renaming():
    assert t.permutable_groups("F(s)= [ANS]+[ANS] then f(t)=[ANS]", 3) == [[0, 1]]
    assert t.permutable_groups("Find a basis {p(x), q(x)}: p(x)=[ANS], q(x)=[ANS]", 2) == [[0, 1]]
    m = t.renaming(["-4*a + 4*b", "a", "b", "d + 57", "d"], ["-4*x2+4*x3", "x2", "x3", "x7+57", "x7"])
    assert m == {"a": "x2", "b": "x3", "d": "x7"}
    assert t.rename("-4*a + 4*b", m) == "-4*x2 + 4*x3"
    assert t.renaming(["(-12, -55)"], ["-12*v+-55*u"]) is None


def test_proportional_triples():
    spec = {"blanks": [[2, 3, 4], [5, 6, 7]], "direction": [5, 4, 4]}
    assert t.proportional_triples(["r", "5", "4", "4", "10", "8", "8"], spec)
    assert t.proportional_triples(["r", "-5", "-4", "-4", "-10", "-8", "-8"], spec)
    assert not t.proportional_triples(["r", "5", "4", "4", "5", "4", "4"], spec)
    assert not t.proportional_triples(["r", "(5*lam, 4*lam, 4*lam)", "5", "4", "4", "10", "8"], spec)


def test_apply_flips_only_open_blanks_and_handles_order():
    runs = [{"uid": "u", "question": "F= [ANS]+[ANS]", "answers": ["b", "a"], "expected_answers": ["a", "b"]}]
    grades = {"u": {"uid": "u", "blanks": [{"blank": 1, "verdict": "wrong"}, {"blank": 2, "verdict": "wrong"}],
                    "n_correct": 0, "all_correct": False}}
    meta = {"x": ("u#1>2", "T1+T5"), "y": ("u#2>1", "T1+T5")}
    rows = t.apply(runs, grades, {}, {"x": "correct", "y": "correct"}, meta)
    assert rows[0]["all_correct"] and grades["u"]["n_correct"] == 0
