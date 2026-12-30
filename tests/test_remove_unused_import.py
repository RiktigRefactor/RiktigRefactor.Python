import textwrap

import pytest
from test_batch_refactorings import request, run_and_execute, statuses

from riktigrefactor.protocol import Position, RemoveUnusedImportRequest, Success
from riktigrefactor.remove_unused_import import remove_unused_import
from riktigrefactor.workspace import Workspace


def test_batch_removes_an_import_and_renames_the_name_that_stays():
    program = textwrap.dedent("""\
        from functools import partial, wraps

        total = 1
        assert partial and total
        """)
    result, new_program = run_and_execute(
        program,
        [
            request("remove-unused-import", (1, 32)),
            request("rename", (3, 1), newName="count"),
        ],
    )
    assert statuses(result) == ["success", "success"], result.to_json()
    assert "wraps" not in new_program


@pytest.mark.parametrize(
    ("other", "is_accepted"),
    [
        ("print(name == 'TYPE_CHECKING')\n", True),
        ("import typing\nsetattr(typing, 'TYPE_CHECKING', True)\n", False),
    ],
)
def test_an_import_for_type_checkers_where_a_string_names_type_checking(
    other, is_accepted
):
    program = "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import shop\n"
    workspace = Workspace.from_texts(
        "/workspace", {"main.py": program, "other.py": other}
    )
    request = RemoveUnusedImportRequest("main.py", Position(3, 12), experimental=True)

    result = remove_unused_import(request, workspace)

    assert isinstance(result, Success) == is_accepted
