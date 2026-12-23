import textwrap

from test_batch_refactorings import request, run_and_execute, statuses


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
