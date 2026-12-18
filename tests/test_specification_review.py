import json

import pytest

from specification_review import review_spec


def test_independent_review():
    question = "Find the length in cm. Use algebra."
    spec = {
        "formal_claim": {"kind": "equality"},
        "blank_schema": [{"units": "cm"}],
        "assumptions": ["positive length"],
        "approach_candidates": ["algebra"],
        "modeler_reasoning": "private draft",
    }
    prompts = []

    def ask(prompt):
        prompts.append(prompt)
        return '{"status":"approved","feedback":""}'

    assert review_spec(question, spec, 1, ask) == {"status": "approved", "feedback": ""}
    prompt, = prompts
    instructions, payload = prompt.rsplit("\n", 1)
    assert "private draft" not in prompt
    assert json.loads(payload) == {
        "original_question": question,
        "n_blanks": 1,
        "spec": {k: v for k, v in spec.items() if k != "modeler_reasoning"},
    }
    for term in ("original question", "formal_claim", "blank_schema", "units", "assumptions", "methods"):
        assert term in instructions


def test_revision():
    raw = '{"status":"revise","feedback":"  Restore the cm units. "}'
    assert review_spec("Length in cm?", {}, 1, lambda _: raw) == {
        "status": "revise", "feedback": "Restore the cm units.",
    }


@pytest.mark.parametrize("raw", [
    None, "", "null", "[]", "{}", '{"status":"approved"}',
    '{"status":"approved","feedback":null}',
    '{"status":"revise","feedback":"  "}',
    '{"status":"Approved","feedback":""}',
    '{"status":[],"feedback":""}',
    '{"status":"approved","feedback":"","extra":false}',
    '{"status":"revise","status":"approved","feedback":""}',
    'Here: {"status":"approved","feedback":""}',
    '{"status":"approved","feedback":""} trailing',
    '```json\n{"status":"approved","feedback":""}\n``` trailing',
])
def test_invalid_response(raw):
    result = review_spec("Question", {}, 0, lambda _: raw)
    assert result["status"] == "invalid"
    assert isinstance(result["feedback"], str)
    assert result["raw"] == (raw if isinstance(raw, str) else repr(raw))


@pytest.mark.parametrize("raw", [
    '```json\n{"status":"approved","feedback":""}\n```',
    '```\n{"status":"approved","feedback":""}\n```',
    '  ```JSON {"status":"approved","feedback":""} ```  ',
])
def test_fenced_response(raw):
    assert review_spec("Question", {}, 0, lambda _: raw) == {"status": "approved", "feedback": ""}


def test_failed_request_is_invalid():
    def ask(_):
        raise TimeoutError("slow")
    result = review_spec("Question", {}, 0, ask)
    assert result["status"] == "invalid" and "TimeoutError" in result["raw"]
