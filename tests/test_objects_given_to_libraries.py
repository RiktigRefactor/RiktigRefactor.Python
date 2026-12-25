import textwrap

from riktigrefactor import Position, RenameRequest, Success, Workspace
from riktigrefactor.rename import rename


def test_a_receiver_that_many_paths_of_calls_can_give_is_looked_at_once():
    number_of_steps = 35  # 2 ** 35 paths
    steps = "".join(
        f"def step{n}(box):\n    step{n - 1}(box)\n    step{n - 1}(box)\n"
        for n in range(1, number_of_steps)
    )
    program = (
        textwrap.dedent("""\
            class Order:
                def total(self):
                    return 1

            def step0(box):
                box.put(Order())

            """)
        + steps
        + f"step{number_of_steps - 1}([])\n"
    )

    result = rename(
        RenameRequest("main.py", Position(2, 9), "amount"),
        Workspace.from_texts("/project", {"main.py": program}),
    )

    assert isinstance(result, Success)
