"""Introduce guard clause: comments on the `if` line, which a test case cannot show (its marker is that line's comment)."""

import textwrap

from inline_approval import verify_inline

from riktigrefactor.introduce_guard_clause import introduce_guard_clause
from riktigrefactor.protocol import IntroduceGuardClauseRequest, Position, Success
from riktigrefactor.workspace import Workspace


def restructured(text: str) -> str:
    workspace = Workspace.from_texts(".", {"main.py": text})
    result = introduce_guard_clause(
        IntroduceGuardClauseRequest("main.py", Position(2, 5)), workspace
    )
    assert isinstance(result, Success), result
    return workspace.apply_edits(result.edits)["main.py"]


def test_a_comment_stays_on_the_negated_header():
    """
    def run(order):
        if not order.paid:  # money first
            return
        ship(order)
    """
    source = textwrap.dedent("""\
        def run(order):
            if order.paid:  # money first
                ship(order)
        """)
    verify_inline(restructured(source))


def test_a_comment_stays_on_a_header_that_is_not_negated():
    """
    def run(order):
        if order.paid:  # money first
            return ship(order)
        # remind
        remind(order)
    """
    source = textwrap.dedent("""\
        def run(order):
            if order.paid:  # money first
                return ship(order)
            else:  # remind
                remind(order)
        """)
    verify_inline(restructured(source))
