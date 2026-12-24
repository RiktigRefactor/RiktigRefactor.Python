"""Tests of Extract Variable that the case format cannot express: another file and the command line."""

from riktigrefactor import cli
from riktigrefactor.extract_variable import extract_variable
from riktigrefactor.protocol import ExtractVariableRequest, Location, Position
from riktigrefactor.workspace import Workspace


def run_command(workspace, *extra_arguments):
    return cli.main(
        [
            "extract-variable",
            "--experimental",
            "--workspace",
            str(workspace),
            "--file",
            "main.py",
            "--range",
            "2:12-2:13",
            "--new-name",
            "seven",
            *extra_arguments,
        ]
    )


def test_the_command_applies_with_additional_occurrences(tmp_path):
    (tmp_path / "main.py").write_text("def f():\n    return 7 or 7\n", encoding="utf-8")
    assert run_command(tmp_path, "--also", "2:17-2:18", "--apply") == 0
    assert (tmp_path / "main.py").read_text(
        encoding="utf-8"
    ) == "def f():\n    seven = 7\n    return seven or seven\n"


def test_an_additional_occurrence_in_another_file_is_refused():
    texts = {
        "main.py": "def f():\n    return 7\n",
        "other.py": "def g():\n    return 7\n",
    }
    request = ExtractVariableRequest(
        "main.py",
        Position(2, 12),
        Position(2, 13),
        "seven",
        additional_occurrences=(
            Location("other.py", Position(2, 12), Position(2, 13)),
        ),
        experimental=True,
    )
    result = extract_variable(request, Workspace.from_texts("root", texts))
    assert result.reasons[0].code == "occurrence-not-supported"
