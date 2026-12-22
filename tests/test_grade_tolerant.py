import pytest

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




def test_normalise_and_split():
    assert t.norm_math("5/[sqrt(2)]") == "5/(sqrt(2))"
    assert t.norm_math("20953.38/[e^{      0.07*      5.00}]") == "20953.38/(e^(0.07*5.00))"
    assert t.norm_math("y(x) == x^2") == "x^2"
    assert t.split_top(t.norm_math("[1/2*sqrt(3), -1/2*sqrt(3)]")) == ["1/2*sqrt(3)", "-1/2*sqrt(3)"]
    assert t.split_top(t.norm_math("(0.866025, -0.866025)")) == ["0.866025", "-0.866025"]
    assert t.split_top("(6*4*x^3*y-6*y^4)*cos(6*x^4*y-6*x*y^4)") == ["(6*4*x^3*y-6*y^4)*cos(6*x^4*y-6*x*y^4)"]


def test_equation_equal_to_zero_matches_an_expression_key():
    # the problem prints "[ANS] = 0", so "(r+8)*(r-6) == 0" answers the blank "(r+8)*(r-6)"
    run = {"uid": "u", "expected_answers": ["(r+8)*(r-6)", "x^2-1=0"], "answer_types": ["EX", "EQ"],
           "answers": ["(r + 8)*(r - 6) == 0", "x^2 - 1 == 0"]}
    items, text = t.build_items([run])
    assert text["u#1"] == "correct"
    assert [i[0] for i in items] == ["u#2"]
    ineq = {"uid": "v", "expected_answers": ["x"], "answer_types": ["EX"], "answers": ["x<=0"]}
    assert t.build_items([ineq])[0][0][1] == ["x<=0"]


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
    assert t.recapture(str(tmp_path), runs, capture) == ["still"]
    assert len(called) == 2 and runs[0]["answers"] == ["20"] and runs[1]["answers"] is None
    saved = json.loads((tmp_path / "down" / "result.json").read_text(encoding="utf-8"))
    assert saved["answers"] == ["20"] and saved["answers_recaptured"] and not (tmp_path / "crash" / "result.json").exists()


def test_text_answers():
    opts = ["at one point", "in a circle", "nowhere"]
    assert t.text_verdict("one point", "at one point", "MCS", opts) == "correct"
    assert t.text_verdict("B", "in a circle", "MCS", opts) == "correct"
    assert t.text_verdict("nowhere", "in a circle", "MCS", opts) == "wrong"
    assert t.text_verdict("True", "T", "TF", []) == "correct"


def test_reworded_choices_from_the_sample_run():
    solutions = ["Unique Solution", "Infinite Solutions", "No Solution"]
    assert t.text_verdict("infinitely many solutions", "INFINITE SOLUTIONS", "MCS", solutions) == "correct"
    assert t.text_verdict("no solutions at all", "INFINITE SOLUTIONS", "MCS", solutions) == "wrong"
    assert t.text_verdict("+infinity", "PINF", "MCS", ["MINF", "PINF"]) == "correct"
    assert t.text_verdict("-infinity", "PINF", "MCS", ["MINF", "PINF"]) == "wrong"
    density = ["is a joint density function", "is not a joint density function"]
    assert t.text_verdict("Yes", "is a joint density function", "MCS", density) == "correct"
    assert t.text_verdict("No", "is a joint density function", "MCS", density) == "wrong"
    assert t.text_verdict("False as stated", "False", "TF", ["True", "False"]) == "correct"
    assert t.text_verdict("True, but only sometimes", "False", "TF", ["True", "False"]) == "wrong"
    hessian = ["The critical point is a local maximum", "The critical point is a saddle point",
               "The discriminant doesn't tell us anything"]
    assert t.resolve_choice("The discriminant doesn", hessian) == hessian[2]
    assert t.text_verdict("negative direction", "Decreasing", "MCS", ["Increasing", "Decreasing"]) == "wrong"


def test_vector_notation_is_turned_into_components():
    assert t.vector_form("-200i+j-200k") == "-200*_vi+_vj-200*_vk"
    assert t.vector_form("(3*x+y^3)i+x^2*yj") == "(3*x+y^3)*_vi+x^2*y*_vj"
    assert t.vector_form("2*pi") is None and t.vector_form("k^2+1") is None and t.vector_form("sin(x)") is None
    assert t.vector_parts("(-200,1,-200)", "-200i+j-200k") == (["-200", "1", "-200"], ["__VEC__", "-200*_vi+_vj-200*_vk"])
    assert t.vector_parts("x+1", "y") is None
    assert t.vector_parts(t.norm_math("49*(e^(-1/5*k*t)-1)/k+77*e^(-1/5*k*t)"),
                          t.norm_math("-5*9.8/k+(77+5*9.8/k)*exp(-k*t/5)")) is None


def test_grade_with_fake_runner():
    runs = [{"uid": "P_v1", "subject": "S", "topic": "T", "expected_answers": ["2", "x^2", "inf", "T"],
             "answers": ["2", "x*x", "oo", "False"], "answer_types": ["NV", "EX", "NV", "TF"],
             "options": [[], [], [], []], "error": None}]
    seen = []

    def runner(script):
        seen.append(script)
        mark = script.split("_MARK = ")[1].splitlines()[0].strip("'\"")
        return mark + '["P_v1#2", "correct", ""]\n', ""

    rows = t.grade(runs, runner=runner)
    verdicts = [b["verdict"] for b in rows[0]["blanks"]]
    assert verdicts == ["correct", "correct", "correct", "wrong"]
    assert rows[0]["n_correct"] == 3 and not rows[0]["all_correct"] and len(seen) == 1


def _runs():
    return [{"uid": "P_v1", "subject": "S", "topic": "T", "expected_answers": ["x^2"], "answers": ["x*x"],
             "answer_types": ["EX"], "options": [[]], "error": None}]


def _mark(script):
    return script.split("_MARK = ")[1].splitlines()[0].strip("'\"")


def test_grade_retries_a_chunk_while_sagecell_is_down_then_succeeds():
    down = RuntimeError(f"{t.SAGECELL_DOWN} after 3 attempts: boom")
    queue, waits = [down, ("", f"{t.SAGECELL_DOWN}: no kernel"), (f"{t.SAGECELL_DOWN}\n", "")], []

    def runner(script):
        if queue:
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return _mark(script) + '["P_v1#1", "correct", ""]\n', ""

    rows = t.grade(_runs(), runner=runner, sleep=waits.append)
    assert rows[0]["blanks"][0]["verdict"] == "correct" and len(waits) == 3
    assert waits == sorted(waits) and max(waits) <= 600 + 1


def test_grade_backoff_is_capped_at_600_seconds():
    calls, waits = [], []

    def runner(script):
        calls.append(1)
        if len(calls) < 12:
            raise RuntimeError(t.SAGECELL_DOWN)
        return _mark(script) + '["P_v1#1", "correct", ""]\n', ""

    t.grade(_runs(), runner=runner, sleep=waits.append)
    assert len(waits) == 11 and 600 <= max(waits) <= 601


def test_grade_gives_unparsed_after_three_retries_when_grader_prints_nothing():
    calls, waits = [], []

    def runner(script):
        calls.append(1)
        return "", ""

    rows = t.grade(_runs(), runner=runner, sleep=waits.append)
    assert rows[0]["blanks"][0]["verdict"] == "unparsed" and rows[0]["blanks"][0]["detail"] == "no grader output"
    assert len(calls) == 4


def test_grade_other_runner_errors_propagate():
    def runner(script):
        raise ValueError("bug")

    with pytest.raises(ValueError):
        t.grade(_runs(), runner=runner, sleep=lambda s: None)


def test_letter_lists_and_negated_choices():
    letters = list("ABCDEFGHIJK")
    assert t.text_verdict("B, C, F, J", "BCFJ", "MCM", letters) == "correct"
    assert t.text_verdict("B, C, F", "BCFJ", "MCM", letters) == "wrong"
    density = ["is a joint density function", "is not a joint density function"]
    assert t.text_verdict("a joint density function", "is a joint density function", "MCS", density) == "correct"
    assert t.text_verdict("not a joint density function", "is a joint density function", "MCS", density) == "wrong"


def test_any_basis_with_the_same_span_is_correct():
    question = ("Find a basis of the kernel. $\\Bigg\\lbrace$ \\begin {array}{c} [ANS] \\\\ [ANS] \\end{array} "
                "$\\Bigg\\rbrace.$ and of the image $\\Bigg\\lbrace$ \\begin {array}{c} [ANS] \\\\ [ANS] \\end{array}, "
                "\\begin {array}{c} [ANS] \\\\ [ANS] \\end{array} $\\Bigg\\rbrace.$")
    assert t.basis_blocks(question) == [(0, 2, 1), (2, 2, 2)]
    assert t.basis_blocks(question.replace("basis", "list")) == []
    assert t.same_basis(["1", "3/4"], ["4", "3"], 2) and not t.same_basis(["1", "1"], ["4", "3"], 2)
    assert not t.same_basis(["1", "2", "2", "4"], ["1", "0", "0", "1"], 2)
    run = {"uid": "U", "question": question, "error": None, "expected_answers": ["4", "3", "1", "0", "0", "1"],
           "answers": ["8", "6", "2", "0", "1", "1"]}
    assert set(t.span_verdicts(run)) == {f"U#{i}" for i in range(1, 7)}
    run["answers"][5] = "0"
    assert not any(k in t.span_verdicts(run) for k in ("U#3", "U#6"))


def test_adjudication_applies_only_to_the_reviewed_text():
    run = {"uid": "U", "answers": ["negative direction", "up"]}
    verdicts = {"U#1": ("wrong", ""), "U#2": ("wrong", "")}
    t.adjudicate(run, verdicts, {"U#1": {"accept": ["negative direction"], "reason": "r"},
                                 "U#2": {"accept": ["down"], "reason": "r"}})
    assert verdicts["U#1"][0] == "correct" and verdicts["U#2"][0] == "wrong"


def test_thousands_separators_are_dropped_only_for_a_single_number():
    run = {"uid": "u", "expected_answers": ["20953.38/[e^{0.07*5.00}]", "(1, 234)"], "answer_types": ["EX", "EX"],
           "answers": ["14,765.60", "1,234"]}
    items = {i[0]: i for i in t.build_items([run])[0]}
    assert items["u#1"][1] == ["14765.60"]
    assert items["u#2"][1] == ["1", "234"]


def test_a_matrix_with_the_same_row_space_is_correct():
    question = ("Find a matrix $B$ whose row space is the smallest invariant subspace. $B=$ \\begin {array}{cc} "
                "[ANS] & [ANS] \\\\ [ANS] & [ANS] \\\\ [ANS] & [ANS] \\end{array}")
    assert t.row_space_blocks(question) == [(0, 2, 3)]
    assert t.row_space_blocks(question.replace("row space", "image")) == []
    assert t.same_row_space(["2", "0", "0", "0", "0", "0"], ["1", "0", "0", "0", "0", "0"], 2)
    assert not t.same_row_space(["1", "1", "0", "0", "0", "0"], ["1", "0", "0", "0", "0", "0"], 2)
    run = {"uid": "R", "question": question, "error": None, "expected_answers": ["1", "0", "0", "1", "0", "0"],
           "answers": ["1", "1", "1", "-1", "0", "0"]}
    assert set(t.span_verdicts(run)) == {f"R#{i}" for i in range(1, 7)}
    run["answers"] = ["1", "1", "2", "2", "0", "0"]
    assert t.span_verdicts(run) == {}


def test_adjudication_can_require_the_whole_answer_list():
    entry = {"accept": ["pi"], "reason": "r", "with_answers": ["8*cos(t) + 8", "8*sin(t)", "pi", "2*pi"]}
    for answers, ok in ((["8*cos(t) + 8", "8*sin(t)", "pi", "2*pi"], True), (["8*cos(t) + 8", "8*sin(t)", "pi", "0"], False)):
        verdicts = {"U#3": ("wrong", "")}
        t.adjudicate({"uid": "U", "answers": answers}, verdicts, {"U#3": entry})
        assert (verdicts["U#3"][0] == "correct") is ok


def test_a_point_written_as_a_solution_dict_matches_a_tuple_key():
    assert t.split_top(t.norm_math("{x: 0, y: -3/2}")) == ["0", "-3/2"]
    assert t.norm_math("(0,0)") == "(0,0)"


# ---------- equivalent forms added on 2026-12-22 (rules T10 to T15) ----------

LIMITS = r"$\int \int [ANS] \int [ANS] [ANS] \int [ANS] dr d\theta = [ANS]$"


def _sage(comparisons):
    from main import select_runner
    got = t.sage_run([[str(i), *c] for i, c in enumerate(comparisons)], lambda s: select_runner()(s, 300))
    return [got[str(i)] for i in range(len(comparisons))]


def _best(got, exp, question=""):
    """The comparisons the grader would make for one blank."""
    return [c[:3] for c in t.math_candidates(got, exp, question, None)]


def test_choice_letters_in_a_list():
    assert t.text_correct("['C', 'D', 'E']", "CDE", "MCM", [], None) == "T4"
    assert t.text_correct('["E", "C", "D"]', "CDE", "MCM", [], None) == "T4"
    assert t.text_correct("['C', 'D']", "CDE", "MCM", [], None) is None
    assert t.text_correct("['C', 'D', 'E', 'F']", "CDE", "MCM", [], None) is None
    assert t.text_correct("D", "DG", "MCM", [], None) is None


def test_equation_answer_to_a_text_blank():
    fix = {"keys": ["x-7"]}
    assert t.text_correct("y == x - 7", "Q(X)", "MCS", [], fix) == "key correction"
    assert t.text_correct("y == x + 7", "Q(X)", "MCS", [], fix) is None
    assert t.text_correct("-7", "Q(X)", "MCS", [], fix) is None


def test_latex_spacing_and_implicit_multiplication():
    assert t.norm("6t^5\\,dt") == "6*t^5"
    assert t.norm("3(x+1)") == "3*(x+1)"
    assert t.norm("1e-5") == "1e-5" and t.norm("2.5E+3") == "2.5E+3"
    assert t.norm("x2+log10(x)") == "x2+log10(x)"


def test_limits_are_swapped_together_or_not_at_all():
    pairs = t.limit_pairs(LIMITS)
    assert pairs == [(0, 1), (2, 3)]
    assert t.limit_pairs("$[ANS] + [ANS]$") == []

    def graded(swapped):
        blanks = [{"blank": i + 1, "verdict": "wrong", "detail": ""} for i in range(4)]
        blanks.append({"blank": 5, "verdict": "correct", "detail": ""})
        runs = [{"uid": "U", "question": LIMITS}]
        meta = {k: (k, "T1") for k in swapped}
        row = t.apply(runs, {"U": {"uid": "U", "blanks": blanks}}, {}, {k: "correct" for k in swapped}, meta)[0]
        return row["n_correct"]

    assert graded(["U#1>2", "U#2>1", "U#3>4", "U#4>3"]) == 5
    assert graded(["U#1>2", "U#2>1"]) == 1


def test_free_parameters_are_named_by_the_blanks_that_hold_them():
    expected = ["-1-4*(x2)-x7", "x2", "x7", "3+x7"]
    assert t.renaming(["-1-4*s-v", "s", "v", "3+x7"], expected) == {"s": "x2", "v": "x7"}
    assert t.renaming(["-1-4*s-s", "s", "s", "3+x7"], expected) is None


def test_equation_with_side_conditions():
    assert t.main_equation("(x*y+log(y)==3,y>0,y==e^4)") == "x*y+log(y)==3"
    assert t.main_equation("(x==1,x==2)") is None
    assert t.main_equation("(x+y==1,x-y==3)") is None
    assert t.main_equation("x*y==3") is None and t.main_equation("") is None


@pytest.mark.sagecell
def test_equivalent_forms_in_sage():
    basis = "Find a basis {p(x), q(x)} for the vector space. p(x)= [ANS], q(x)= [ANS]"
    right = [
        ("e^(-1/10*log(t - 6) + 1/10*log(-t + 16))", "((16-t)/(t-6))**(1/(2*5))", ""),
        ("1/9*x^2 + 1", "9+x^2", basis),
        ("6t^5\\,dt", "6*t^5 dt", ""),
        ("(-x^3*y + y^2*sin(x) - x^2 + y*log(y) - y == 3*e^4, y > 0, y == e^4)",
         "y^2*sin(x)-x^3*y-x^2+y*ln(y)-y-[e^4*ln(e^4)-e^4]", ""),
    ]
    wrong = [
        ("e^(-1/10*log(t - 6) + 1/5*log(-t + 16))", "((16-t)/(t-6))**(1/(2*5))", ""),  # other exponent
        ("x*abs(sqrt(x-20))/sqrt(x-20)", "x", ""),                                      # only part of the domain
        ("sqrt(x-20)*sqrt(x-21)", "sqrt((x-20)*(x-21))", ""),                                         # sign
        ("1/9*x^2 + 1", "9+x^2", "p(x)= [ANS], q(x)= [ANS]"),                         # scale outside a basis question
        ("1/9*x^2 + 2", "9+x^2", basis),                                              # other direction
        ("(x*y == 4, y > 0)", "x*y-3", ""),
        ("0.10", "0.100125", ""),                                                     # too coarse
    ]
    cases = [(i, c) for i, args in enumerate(right + wrong) for c in _best(*args)]
    verdicts = _sage([c for _, c in cases])
    accepted = {i for (i, _), v in zip(cases, verdicts) if v == "correct"}
    assert accepted == set(range(len(right)))


def test_unordered_list_type_stays_unordered_in_the_tolerant_pass():
    run = {"uid": "U", "question": "Eigenvalues: [ANS]", "error": None, "answers": ["3,\\ 2"],
           "expected_answers": ["(2, 3)"], "answer_types": ["UOL"]}
    row = {"blanks": [{"blank": 1, "verdict": "unparsed"}]}
    for kind, unordered in (("UOL", True), ("OL", False)):
        items = t.plan([dict(run, answer_types=[kind])], {"U": row}, {})[1]
        assert [(i[1], i[2], i[3]["unordered"]) for i in items] == [(["3", "2"], ["2", "3"], unordered)]
