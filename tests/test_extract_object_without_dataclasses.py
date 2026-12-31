from test_batch_refactorings import request, run_and_execute

from riktigrefactor.target_python import Target


def test_it_refuses_with_a_python_that_has_no_dataclasses(monkeypatch):
    monkeypatch.setattr(Target, "has_dataclasses", False)
    program = "def area(width, height):\n    return width * height\n\n\nassert area(2, 3) == 6\n"

    result, new_program = run_and_execute(
        program,
        [
            request(
                "extract-object-from-arguments",
                (1, 5),
                parameters=["width", "height"],
                typeName="Size",
            )
        ],
    )

    [action] = result.actions
    assert [reason.code for reason in action.result.reasons] == [
        "parameters-not-groupable"
    ]
    assert new_program == program
