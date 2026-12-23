"""The refactorings that wrap or move code refuse their own result when it is not the same code with the same bindings."""

import pytest

from riktigrefactor.extract_iife import Extraction, extract_iife
from riktigrefactor.markers import strip_markers
from riktigrefactor.protocol import ExtractIifeRequest, Success
from riktigrefactor.workspace import Workspace

EXPRESSION = "def f(a, b):\n    return a - b  # [a - b]\n"
STATEMENTS = (
    "def f(a, b):\n    # [\n    c = a - b\n    d = b - a\n    # ]\n    return c, d\n"
)


def extract_with_a_bug(monkeypatch, source, right, wrong):
    """Extracts the selection, after replacing part of the text that the tool generates, as a bug in it could."""
    generate = Extraction.generate

    def generate_with_a_bug(self, plan):
        new_text, *rest = generate(self, plan)
        assert right in new_text
        return (new_text.replace(right, wrong), *rest)

    monkeypatch.setattr(Extraction, "generate", generate_with_a_bug)
    text, selection = strip_markers(source)
    workspace = Workspace.from_texts("/project", {"main.py": text})
    return extract_iife(
        ExtractIifeRequest("main.py", selection.start, selection.end), workspace
    )


def test_without_a_bug_the_result_is_accepted(monkeypatch):
    assert isinstance(
        extract_with_a_bug(monkeypatch, EXPRESSION, "a - b", "a - b"), Success
    )
    assert isinstance(
        extract_with_a_bug(monkeypatch, STATEMENTS, "a - b", "a - b"), Success
    )


@pytest.mark.parametrize(
    ("source", "right", "wrong"),
    [
        (EXPRESSION, "a - b", "b - a"),
        (EXPRESSION, "a - b", "a + b"),
        (EXPRESSION, "a - b", "a - b - 0"),
        (EXPRESSION, "(a, b)", "(b, a)"),
        (EXPRESSION, "lambda a, b:", "lambda b, a:"),
        (STATEMENTS, "c = a - b\n        d = b - a", "d = b - a\n        c = a - b"),
        (STATEMENTS, "return c, d", "return d, c"),
        (STATEMENTS, "c, d = _extracted1(a, b)", "d, c = _extracted1(a, b)"),
        (STATEMENTS, "= _extracted1(a, b)", "= _extracted1(b, a)"),
        (STATEMENTS, "        return c, d", "        c = d\n        return c, d"),
        (STATEMENTS, "    c, d = _ex", "    print(a)\n    c, d = _ex"),
    ],
)
def test_changed_code_is_refused(monkeypatch, source, right, wrong):
    result = extract_with_a_bug(monkeypatch, source, right, wrong)
    assert result.reasons[0].code == "internal-verification-failed"
