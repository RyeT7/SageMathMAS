import json
import types

import pytest
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook, new_output

import main_v4 as m


class FakeClient:
    def __init__(self, content=None, error=None):
        self.calls, self._content, self._error = [], content, error
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        usage = types.SimpleNamespace(prompt_tokens=100, completion_tokens=20, total_tokens=120)
        message = types.SimpleNamespace(content=self._content)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)], usage=usage)


def _nb(n_figures=1):
    nb = new_notebook()
    cells = [new_markdown_cell("Look for the red curve.")]
    cells[0].metadata[m.ROLE_KEY] = "visualization"
    for i in range(n_figures):
        fig = new_code_cell("g.show()")
        fig.metadata[m.ROLE_KEY] = "visualization"
        fig.outputs = [new_output("display_data", data={"image/png": f"PNG{i}", "text/plain": "<Figure>"})]
        cells += [fig, new_markdown_cell(f"The graph shows curve {i}.")]
    nb.cells = cells
    return nb


def test_check_figures_without_figures_makes_no_call():
    client = FakeClient("{}")
    assert m.check_figures(new_notebook(), client)["status"] == "no_figures" and not client.calls


def test_check_figures_sends_images_and_prose_and_parses_verdict():
    client = FakeClient(json.dumps({"consistent": False, "issues": ["the curve is blue, not red"]}))
    result = m.check_figures(_nb(), client)
    assert result["status"] == "inconsistent" and result["issues"] == ["the curve is blue, not red"]
    assert result["usage"]["prompt_tokens"] == 100 and result["usage"]["completion_tokens"] == 20
    parts = client.calls[0]["messages"][0]["content"]
    assert client.calls[0]["model"] == m.OPENAI_MODEL.removeprefix("openai/")
    assert any(p["type"] == "image_url" and p["image_url"]["url"] == "data:image/png;base64,PNG0" for p in parts)
    text = " ".join(p["text"] for p in parts if p["type"] == "text")
    assert "Look for the red curve." in text and "The graph shows curve 0." in text


def test_check_figures_consistent_and_image_cap():
    client = FakeClient('{"consistent": true, "issues": []}')
    assert m.check_figures(_nb(5), client)["status"] == "consistent"
    parts = client.calls[0]["messages"][0]["content"]
    assert sum(p["type"] == "image_url" for p in parts) == 3


def test_check_figures_records_api_error_instead_of_raising():
    result = m.check_figures(_nb(), FakeClient(error=RuntimeError("boom")))
    assert result["status"] == "error" and "boom" in result["error"]
    assert m.check_figures(_nb(), FakeClient("not json"))["status"] == "error"


@pytest.mark.parametrize("args,expected", [
    (("incorrect", True, None, "technical_approved", False), True),
    (("incorrect", True, None, "technical_approved", True), False),
    (("incorrect", False, None, "technical_approved", False), False),
    (("incorrect", True, "ANSWERS has 1 entries", "technical_approved", False), False),
    (("incorrect", True, None, "needs_technical_revision", False), False),
    (("verified", True, None, "technical_approved", False), False),
    ((None, True, None, "technical_approved", False), False),
])
def test_should_review_claim(args, expected):
    assert m.should_review_claim(*args) is expected
