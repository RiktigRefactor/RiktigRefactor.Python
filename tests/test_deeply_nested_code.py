"""A caller of the library has Python's own recursion limit, which the command line raises (see cli.py)."""

import json
import textwrap

import pytest
from test_batch_refactorings import request

from riktigrefactor.batch import parse_actions, run_batch
from riktigrefactor.protocol import Location, Position, RefusalCodes, Success
from riktigrefactor.refactorings import REFACTORINGS_BY_NAME
from riktigrefactor.workspace import Workspace

FUNCTION_WITH_MANY_ELIF_CLAUSES = (
    "\n\ndef pick(number):\n"
    "    if number == 0:\n"
    "        return 0\n"
    + "".join(
        f"    elif number == {value}:\n        return {value}\n"
        for value in range(1, 400)
    )
)
PROGRAM_AND_POSITION = {
    "introduce-guard-clause": (
        """\
        def guard(log, a):
            if a:
                log.append(1)
        """,
        Position(2, 5),
    ),
    "split-and-condition": (
        """\
        def split(log, a, b):
            if a and b:
                log.append(1)
        """,
        Position(2, 5),
    ),
    "join-nested-ifs": (
        """\
        def join(log, a, b):
            if a:
                if b:
                    log.append(1)
        """,
        Position(2, 5),
    ),
    "consolidate-duplicate-conditional-fragments": (
        """\
        def consolidate(log, a):
            if a:
                log.append(1)
                log.append(3)
            else:
                log.append(2)
                log.append(3)
        """,
        Position(2, 5),
    ),
    "move-statement-into-branches": (
        """\
        def move(log, a):
            if a:
                log.append(1)
            else:
                log.append(2)
            log.append(3)
        """,
        Position(6, 5),
    ),
}


def workspace_with(function: str) -> Workspace:
    text = textwrap.dedent(function) + FUNCTION_WITH_MANY_ELIF_CLAUSES
    return Workspace.from_texts("/project", {"main.py": text})


@pytest.mark.parametrize("name", PROGRAM_AND_POSITION)
def test_works_or_refuses(name):
    function, position = PROGRAM_AND_POSITION[name]
    refactoring = REFACTORINGS_BY_NAME[name]
    location = Location("main.py", position, position)

    result = refactoring.run(
        refactoring.request_from_protocol(location, {}), workspace_with(function)
    )

    if not isinstance(result, Success):
        assert [reason.code for reason in result.reasons] == [
            RefusalCodes.NESTED_TOO_DEEPLY
        ]


def test_a_batch_works_or_refuses():
    function, position = PROGRAM_AND_POSITION["split-and-condition"]
    actions = parse_actions(
        "\n".join(
            [
                json.dumps(request("rename", (1, 5), newName="renamed")),
                json.dumps(
                    request("split-and-condition", (position.line, position.column))
                ),
            ]
        )
    )

    result = run_batch(
        actions, workspace_with(function), best_effort=True, allow_experimental=True
    )

    reasons = [
        reason.code
        for action in result.actions
        if not isinstance(action.result, Success)
        for reason in action.result.reasons
    ]
    assert set(reasons) <= {RefusalCodes.NESTED_TOO_DEEPLY}
