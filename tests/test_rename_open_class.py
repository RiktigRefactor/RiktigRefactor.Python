import json

from inline_approval import verify_inline

from riktigrefactor.batch import BatchStatus, parse_actions, run_actions_together
from riktigrefactor.cli import build_argument_parser
from riktigrefactor.protocol import Position, Refused, RenameRequest
from riktigrefactor.rename import rename
from riktigrefactor.workspace import Workspace

_PROGRAM_WITH_AN_ESCAPING_CLASS = """class C:
    def __init__(self):
        self.x = 1


class D:
    def __init__(self):
        self.x = 2


classes = [C]
"""


def _workspace_with_an_escaping_class(tmp_path):
    (tmp_path / "main.py").write_bytes(_PROGRAM_WITH_AN_ESCAPING_CLASS.encode())
    return Workspace.load(tmp_path)


def test_refusal_suggests_the_option(tmp_path):
    workspace = _workspace_with_an_escaping_class(tmp_path)

    refused = rename(RenameRequest("main.py", Position(3, 14), "y"), workspace)

    assert isinstance(refused, Refused), refused
    assert "allowOpenClass" in refused.reasons[0].suggestion


def test_command_line_has_the_flag():
    arguments = build_argument_parser().parse_args(
        ["rename", "--new-name", "y", "--allow-open-class"]
    )

    assert arguments.allow_open_class


def test_batch_renames_the_attribute_of_an_open_class(tmp_path):
    """
    class C:
        def __init__(self):
            self.y = 1


    class D:
        def __init__(self):
            self.x = 2


    classes = [C]
    """
    workspace = _workspace_with_an_escaping_class(tmp_path)
    request = RenameRequest("main.py", Position(3, 14), "y", allow_open_class=True)
    action = json.dumps(request.to_json(workspace.root_text))

    result = run_actions_together(
        parse_actions(action, workspace), workspace, best_effort=False
    )

    assert result.status == BatchStatus.SUCCESS, result.to_json()
    new_text = workspace.apply_edits(result.edits)["main.py"]
    verify_inline(new_text)
