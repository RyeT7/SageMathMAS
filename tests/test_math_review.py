import json
from unittest.mock import Mock

import pytest

from math_review import review_math


def test_independent_review_includes_all_inputs():
    question = "Find the perimeter and area of a square of side 2 cm."
    answers = ["8 cm", "4 cm²"]
    code = "side = 2"
    ask = Mock(return_value='{"status":"approved","feedback":"Both correct.","verified":true}')
    assert review_math(question, answers, code, ask) == {
        "status": "approved", "feedback": "Both correct."
    }
    ask.assert_called_once()
    instructions, data = ask.call_args.args[0].rsplit("\n", 1)
    assert json.loads(data) == {"question": question, "answers": answers, "code": code}
    for term in ("independently", "each answer", "completeness", "units"):
        assert term in instructions.lower()


def test_fenced_revision():
    raw = '```json\n{"status":"revise","feedback":" Include cm² for area. "}\n```'
    assert review_math("Area in cm²?", ["4"], "", lambda _: raw) == {
        "status": "revise", "feedback": "Include cm² for area."
    }


@pytest.mark.parametrize("raw", [
    None, "approved", "[]", "{}", '{"status":"verified","feedback":"ok"}',
    '{"status":"approved","feedback":false}', '{"status":"revise","feedback":" "}',
    '{"status":"approved"}', '{"status":"invalid","feedback":"Unclear problem."}',
])
def test_invalid_review(raw):
    result = review_math("2+2?", ["4"], "", lambda _: raw)
    assert result["status"] == "invalid"
    assert isinstance(result["feedback"], str)


def test_request_failure_does_not_expose_exception():
    result = review_math("2+2?", ["4"], "", Mock(side_effect=RuntimeError("private detail")))
    assert result["status"] == "invalid"
    assert "private detail" not in result["feedback"]
