"""Convert to Instance Method composed with Move to Module Level, and its command."""

from program_runner import run_program

from riktigrefactor import cli
from riktigrefactor.convert_to_instance_method import convert_to_instance_method
from riktigrefactor.move_to_module_level import move_to_module_level
from riktigrefactor.protocol import (
    ConvertToInstanceMethodRequest,
    MoveToModuleLevelRequest,
    Position,
    Success,
)
from riktigrefactor.workspace import Workspace

NESTED_FUNCTION_IN_A_METHOD = """class Game:
    def __init__(self, points):
        self.points = points

    def score(self):
        def tie_score(game):
            return game.points * 2

        return tie_score(self)


assert Game(2).score() == 4
"""

NESTED_FUNCTION_AS_A_METHOD = """class Game:
    def __init__(self, points):
        self.points = points

    def score(self):
        return self.tie_score()

    def tie_score(game):
        return game.points * 2


assert Game(2).score() == 4
"""


def test_a_nested_function_in_a_method_becomes_a_method_by_moving_it_to_module_level_first(
    tmp_path,
):
    workspace = Workspace.from_texts(tmp_path, {"main.py": NESTED_FUNCTION_IN_A_METHOD})
    moved = move_to_module_level(
        MoveToModuleLevelRequest("main.py", Position(6, 13), experimental=True),
        workspace,
    )
    assert isinstance(moved, Success), moved
    workspace = Workspace.from_texts(tmp_path, workspace.apply_edits(moved.edits))
    assert workspace.files["main.py"].text.startswith("def tie_score(game):")

    converted = convert_to_instance_method(
        ConvertToInstanceMethodRequest(
            "main.py", Position(1, 5), "game", experimental=True
        ),
        workspace,
    )
    assert isinstance(converted, Success), converted
    result = workspace.apply_edits(converted.edits)["main.py"]
    assert result == NESTED_FUNCTION_AS_A_METHOD
    (tmp_path / "main.py").write_bytes(result.encode())
    assert run_program(tmp_path).passed


def test_the_command_takes_the_receiver(tmp_path, capsys):
    program = "def label(game):\n    return 1\n\n\nclass Game:\n    def show(self):\n        return label(self)\n"
    (tmp_path / "app.py").write_bytes(program.encode())
    arguments = [
        "convert-to-instance-method",
        "--workspace",
        str(tmp_path),
        "--file",
        "app.py",
        "--at",
        "1:5",
    ]
    arguments += [
        "--receiver",
        "game",
        "--selection-pattern",
        "def (label)",
        "--experimental",
        "--apply",
    ]
    assert cli.main(arguments) == cli.EXIT_SUCCESS
    expected = "class Game:\n    def show(self):\n        return self.label()\n\n    def label(game):\n        return 1\n"
    assert (tmp_path / "app.py").read_text(encoding="utf-8") == expected
