"""Unroll Loop: the selectionPattern, and refusals a test case cannot show (its marker is the header's comment)."""

from riktigrefactor.protocol import Position, Refused, Success, UnrollLoopRequest
from riktigrefactor.unroll_loop import unroll_loop
from riktigrefactor.workspace import Workspace


def refusal_code(text: str) -> str:
    workspace = Workspace.from_texts(".", {"main.py": text})
    result = unroll_loop(
        UnrollLoopRequest("main.py", Position(1, 1), experimental=True), workspace
    )
    assert isinstance(result, Refused)
    return result.reasons[0].code


def test_a_comment_on_the_header_would_be_lost():
    assert (
        refusal_code("for i in range(2):  # two passes\n    print(i)\n")
        == "loop-layout-not-supported"
    )


def test_the_pattern_names_the_for_keyword():
    workspace = Workspace.from_texts(
        ".", {"main.py": "for i in range(2):\n    print(i)\n"}
    )
    matching = UnrollLoopRequest(
        "main.py",
        Position(1, 1),
        selection_pattern=r"(for) i in range\(2\)",
        experimental=True,
    )
    assert isinstance(unroll_loop(matching, workspace), Success)
    other = UnrollLoopRequest(
        "main.py", Position(1, 1), selection_pattern="while", experimental=True
    )
    assert unroll_loop(other, workspace).reasons[0].code == "selection-pattern-mismatch"


def test_a_header_on_several_lines_is_refused():
    assert (
        refusal_code("for i in range(\n    2,\n):\n    print(i)\n")
        == "loop-layout-not-supported"
    )
