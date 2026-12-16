"""Tests of Extract Method that the case format cannot express: the command line, batch mode, and the commit message."""

import json
import re
from pathlib import Path

import pytest

from riktigrefactor import cli
from riktigrefactor.batch import parse_actions, run_batch
from riktigrefactor.commit_message import commit_message
from riktigrefactor.extract_method import extract_method
from riktigrefactor.protocol import ExtractMethodRequest, Position, Refused
from riktigrefactor.workspace import Workspace

PROGRAM = "def invoice(subtotal, rate):\n    tax = subtotal * rate\n    return subtotal + tax\n"
EXTRACTED = (
    "def compute_tax(subtotal, rate):\n"
    "    return subtotal * rate\n"
    "\n"
    "def invoice(subtotal, rate):\n"
    "    tax = compute_tax(subtotal, rate)\n"
    "    return subtotal + tax\n"
)
RANGE = "2:11-2:26"


def run_command(workspace, *extra_arguments):
    arguments = ["extract-method", "--workspace", str(workspace), "--file", "main.py"]
    return cli.main([*arguments, "--range", RANGE, *extra_arguments])


def test_the_command_applies_with_the_new_name(tmp_path):
    (tmp_path / "main.py").write_text(PROGRAM, encoding="utf-8", newline="")
    arguments = ["--new-name", "compute_tax", "--apply"]
    assert run_command(tmp_path, *arguments, "--experimental") == cli.EXIT_SUCCESS
    assert (tmp_path / "main.py").read_text(encoding="utf-8") == EXTRACTED


def test_the_command_is_refused_without_the_experimental_flag(tmp_path, capsys):
    (tmp_path / "main.py").write_text(PROGRAM, encoding="utf-8", newline="")
    arguments = ["--new-name", "compute_tax", "--apply"]
    assert run_command(tmp_path, *arguments) == cli.EXIT_REFUSED
    assert "experimental-refactoring" in capsys.readouterr().err
    assert (tmp_path / "main.py").read_text(encoding="utf-8") == PROGRAM


def test_line_endings_of_the_file_are_kept():
    program = PROGRAM.replace("\n", "\r\n")
    workspace = Workspace.from_texts("/project", {"main.py": program})
    request = ExtractMethodRequest(
        "main.py", Position(2, 11), Position(2, 26), "compute_tax"
    )
    result = extract_method(request, workspace)
    assert workspace.apply_edits(result.edits)["main.py"] == EXTRACTED.replace(
        "\n", "\r\n"
    )


def test_a_carriage_return_alone_in_a_string_stays_in_the_string():
    program = 'def f(a):\n    if a:\n        s = """a\rb"""\n        t = 1\n        return s, t\n'
    workspace = Workspace.from_texts("/project", {"main.py": program})
    request = ExtractMethodRequest("main.py", Position(3, 9), Position(5, 14), "make")
    result = extract_method(request, workspace)
    assert workspace.apply_edits(result.edits)["main.py"] == (
        "def make():\n"
        '    s = """a\rb"""\n'
        "    t = 1\n"
        "    return s, t\n"
        "\n"
        "def f(a):\n"
        "    if a:\n"
        "        s, t = make()\n"
        "        return s, t\n"
    )


def test_line_endings_that_are_a_carriage_return_alone_are_kept():
    program = PROGRAM.replace("\n", "\r")
    workspace = Workspace.from_texts("/project", {"main.py": program})
    request = ExtractMethodRequest(
        "main.py", Position(2, 11), Position(2, 26), "compute_tax"
    )
    result = extract_method(request, workspace)
    assert workspace.apply_edits(result.edits)["main.py"] == EXTRACTED.replace(
        "\n", "\r"
    )


def test_a_position_past_a_carriage_return_says_that_it_ends_the_line():
    workspace = Workspace.from_texts(
        "/project", {"main.py": PROGRAM.replace("\n", "\r")}
    )
    request = ExtractMethodRequest(
        "main.py", Position(1, 40), Position(1, 55), "compute_tax"
    )
    result = extract_method(request, workspace)
    assert result.reasons[0].message == (
        "1:40 is not a position in main.py: line 1 has 28 characters, "
        "and a carriage return alone ends a line, as it does for Python."
    )


def test_a_file_of_one_line_without_a_line_break_gets_the_function_above_it():
    workspace = Workspace.from_texts("/project", {"main.py": "def f(a): return a + 1"})
    request = ExtractMethodRequest("main.py", Position(1, 18), Position(1, 23), "add")
    result = extract_method(request, workspace)
    assert workspace.apply_edits(result.edits)["main.py"] == (
        "def add(a):\n    return a + 1\n\ndef f(a): return add(a)"
    )


def test_the_commit_subject_names_the_new_function_and_where_it_came_from():
    workspace = Workspace.from_texts("/project", {"main.py": PROGRAM})
    request = ExtractMethodRequest(
        "main.py", Position(2, 11), Position(2, 26), "compute_tax"
    )
    result = extract_method(request, workspace)
    message = commit_message("extract-method", request, workspace, result)
    assert message.subject == ". r extract method `compute_tax` from `invoice`"


def batch_request(new_name, start, end):
    location = {
        "file": "main.py",
        "start": {"line": start[0], "column": start[1]},
        "end": {"line": end[0], "column": end[1]},
    }
    return json.dumps(
        {
            "refactoring": "extract-method",
            "location": location,
            "options": {"newName": new_name},
        }
    )


def run_batch_of(*requests):
    workspace = Workspace.from_texts("/project", {"main.py": PROGRAM})
    result = run_batch(
        parse_actions("\n".join(requests)),
        workspace,
        best_effort=True,
        allow_experimental=True,
    )
    codes = [
        action.result.reasons[0].code
        if action.result.status == "refused"
        else "success"
        for action in result.actions
    ]
    return codes, workspace.apply_edits(result.edits).get("main.py", PROGRAM)


def test_two_extractions_from_one_function_apply_together():
    codes, new_program = run_batch_of(
        batch_request("compute_tax", (2, 11), (2, 26)),
        batch_request("add", (3, 12), (3, 26)),
    )
    assert codes == ["success", "success"]
    namespace = {}
    exec(compile(new_program, "main.py", "exec"), namespace)
    assert namespace["invoice"](100, 2) == 300
    assert namespace["compute_tax"](100, 2) == 200
    assert namespace["add"](1, 2) == 3


def test_two_extractions_with_one_name_conflict():
    codes, _ = run_batch_of(
        batch_request("compute", (2, 11), (2, 26)),
        batch_request("compute", (3, 12), (3, 26)),
    )
    assert codes[0] == "success"
    assert codes[1] != "success"


def test_the_documentation_answers_every_hazard_with_cases_that_exist():
    docs = Path(__file__).parent.parent / "docs"
    rows = [
        line
        for line in (docs / "extract-method.md").read_text("utf-8").splitlines()
        if line.startswith("| [H-")
    ]
    assert [re.match(r"\| \[(H-\d+)\]", row).group(1) for row in rows] == [
        f"H-{number}" for number in range(1, 21)
    ]
    for row in rows:
        for link in re.findall(r"\]\((\.\./tests/cases/[^)]+)\)", row):
            assert (docs / link / "case.json").is_file(), link


@pytest.mark.parametrize(
    "entry",
    [
        "rates.pyc",
        "rates.pyd",
        "rates.cp315-win_amd64.pyd",
        "rates.cpython-315-x86_64-linux-gnu.so",
        "rates/__pycache__/x.cpython-315.pyc",
    ],
)
def test_an_entry_of_the_package_directory_in_any_form_takes_the_name(tmp_path, entry):
    """A module without source, an extension module, and a directory that is left with only `__pycache__` (a namespace
    package) can each be imported as `shop.rates`, which binds the attribute over the new function.
    """
    (tmp_path / "shop").mkdir()
    (tmp_path / "shop" / "__init__.py").write_text(
        "def price(amount):\n    return amount * 2 + 1\n", encoding="utf-8"
    )
    (tmp_path / "shop" / entry).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "shop" / entry).write_bytes(b"")
    request = ExtractMethodRequest(
        "shop/__init__.py", Position(2, 12), Position(2, 22), "rates"
    )
    result = extract_method(request, Workspace.load(tmp_path))
    assert isinstance(result, Refused)
    assert [reason.code for reason in result.reasons] == ["function-name-taken"]
