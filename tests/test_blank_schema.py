import pytest

from blank_schema import schema_prompt, validate_answers, validate_schema


SCHEMA = [
    {"type": "scalar"},
    {"type": "vector", "length": 2},
    {"type": "choice", "choices": ["A", "B"]},
    {"type": "expression"},
    {"type": "unordered_list", "length": 2},
]


def test_prompt_and_schema():
    prompt = schema_prompt(5)
    assert "blank_schema" in prompt and "5" in prompt
    assert all(spec["type"] in prompt for spec in SCHEMA)
    assert validate_schema(SCHEMA, 5) == []
    assert validate_schema(SCHEMA, 4)
    assert validate_schema(None, 0)
    assert validate_schema([], 0) == validate_answers([], []) == []


@pytest.mark.parametrize("spec", [
    None, {}, {"type": []}, {"type": "unknown"},
    {"type": "scalar", "answer": 1}, {"type": "scalar", "length": 1},
    {"type": "vector", "length": True}, {"type": "unordered_list", "length": -1},
    {"type": "choice"}, {"type": "choice", "choices": "AB"},
    {"type": "choice", "choices": []}, {"type": "choice", "choices": ["A", " A"]},
    {"type": "choice", "choices": [1]}, {"type": "choice", "choices": [" "]},
])
def test_malformed_schema(spec):
    # a bad schema is the Modeler's error: the answer is still checked, as a generic math value
    assert validate_schema([spec], 1)
    assert validate_answers([spec], ["1"]) == []
    assert validate_answers([spec], ["The answer is one."])


@pytest.mark.parametrize("roots", ["[2, -1]", "[-1, 2]", "{2, -1}", "[(1, 2), (3, 4)]"])
def test_captured_answers(roots):
    answers = ["-sqrt(2)/3 + I", "(f(x, y), 1/2)", " A ", "x^2 + sin(y)", roots]
    assert validate_answers(SCHEMA, answers) == []


def test_all_errors_are_numbered():
    errors = validate_answers(SCHEMA, ["", "(1,)", "C", "x +", "[1]"])
    assert len(errors) == 5
    for i, error in enumerate(errors, 1):
        assert f"Blank {i}" in error


@pytest.mark.parametrize("index,value", [
    (0, None), (0, ""), (0, "True"), (0, "The value is 3"),
    (1, "(1,)"), (1, "((1,2),3)"), (1, "[1,2,3]"),
    (2, "A or B"), (2, "cannot be determined"), (3, "x.__class__"), (4, "[1]"),
])
def test_wrong_format(index, value):
    assert validate_answers([SCHEMA[index]], [value])


@pytest.mark.parametrize("index,value", [
    (0, "x"), (0, "[3]"), (0, "2, 3"), (1, "3"), (3, "[1,4]"), (3, "[x,y]"), (4, "1"),
])
def test_other_math_shape_is_accepted(index, value):
    # the schema type is the Modeler's guess; a well-formed math value of another shape is not rejected
    assert validate_answers([SCHEMA[index]], [value]) == []


def test_answer_count_and_unknown_length():
    schema = [{"type": "unordered_list"}]
    assert validate_answers(schema, ["[]"]) == []
    assert validate_answers(schema, None)
    assert validate_answers(schema, [])
    assert validate_answers(schema, ["[]", "[]"])
