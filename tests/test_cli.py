import json
import os
import stat
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from inline_approval import (
    verify_inline,
    with_the_error_wording_of_the_latest_python,
)
from running_python import save_the_running_version_for

from riktigrefactor import batch, cli
from riktigrefactor.protocol import Position, Success, TextEdit
from riktigrefactor.refactorings import REFACTORINGS
from riktigrefactor.version import VERSION

REPOSITORY = Path(__file__).parent.parent


@pytest.fixture
def project(tmp_path):
    (tmp_path / "app.py").write_bytes(b"count = 1\nprint(count)\n")
    return tmp_path


def replace_rename_with(monkeypatch, run):
    monkeypatch.setitem(
        cli.REFACTORINGS_BY_NAME,
        "rename",
        replace(cli.REFACTORINGS_BY_NAME["rename"], run=run),
    )


def fake_rename(edits):
    def rename(request, workspace):
        fake_rename.request = request
        return Success(workspace.root_text, tuple(edits))

    return rename


@pytest.mark.skipif(
    sys.version_info < (3, 11), reason="the option -P is new in Python 3.11"
)
def test_the_documented_python_m_command_does_not_run_files_of_the_workspace(
    tmp_path,
):
    documented = "python -P -m riktigrefactor"
    assert f"`{documented}`" in (REPOSITORY / "docs" / "command-line.md").read_text(
        encoding="utf-8"
    )
    assert f"exec {documented} " in (REPOSITORY / "run").read_text(encoding="utf-8")
    for name in ("keyword", "types"):
        (tmp_path / f"{name}.py").write_text(
            "raise SystemExit('the workspace file ran')\n", encoding="utf-8"
        )
    (tmp_path / "app.py").write_text("_count = 1\nprint(_count)\n", encoding="utf-8")
    save_the_running_version_for(tmp_path)

    completed = subprocess.run(
        [
            sys.executable,
            "-P",
            "-m",
            "riktigrefactor",
            "rename",
            "--file",
            "app.py",
            "--at",
            "1:1",
            "--new-name",
            "total",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )

    assert (completed.returncode, completed.stderr) == (0, "")
    assert "+total = 1" in completed.stdout


def test_a_refusal_has_exit_code_1(project, capsys):
    code = cli.main(
        [
            "rename",
            "--workspace",
            str(project),
            "--file",
            "app.py",
            "--at",
            "1:9",
            "--new-name",
            "n",
        ]
    )
    assert code == cli.EXIT_REFUSED
    assert "no-symbol" in capsys.readouterr().err


def test_json_prints_the_protocol_result(project, capsys):
    code = cli.main(
        [
            "extract-iife",
            "--workspace",
            str(project),
            "--file",
            "app.py",
            "--range",
            "1:1-1:6",
            "--json",
        ]
    )
    assert code == cli.EXIT_REFUSED
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == "refused"
    assert printed["reasons"][0]["code"] == "expression-is-assignment-target"
    assert printed["workspaceRoot"] == str(project.resolve())


def test_extract_iife_previews_and_applies(tmp_path, capsys):
    """
    --- a/app.py
    +++ b/app.py
    @@ -1,2 +1,2 @@
     def f(a, b):
    -    return a + b
    +    return (lambda a, b: a + b)(a, b)
    === app.py after --apply
    def f(a, b):
        return (lambda a, b: a + b)(a, b)
    """
    (tmp_path / "app.py").write_bytes(b"def f(a, b):\n    return a + b\n")
    arguments = [
        "extract-iife",
        "--workspace",
        str(tmp_path),
        "--file",
        "app.py",
        "--range",
        "2:12-2:17",
    ]
    assert cli.main(arguments) == cli.EXIT_SUCCESS
    preview = capsys.readouterr().out
    assert cli.main([*arguments, "--apply"]) == cli.EXIT_SUCCESS
    verify_inline(
        f"{preview}=== app.py after --apply\n{(tmp_path / 'app.py').read_text()}"
    )


def test_a_reader_that_closes_the_pipe_early_is_not_a_failure_of_the_tool(project):
    process = subprocess.Popen(
        [sys.executable, "-m", "riktigrefactor", "skill"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**os.environ, "PYTHONPATH": str(REPOSITORY / "src")},
    )
    process.stdout.close()
    errors = process.stderr.read()
    process.stderr.close()

    assert (process.wait(), errors) == (cli.EXIT_ERROR, b"")


def test_unknown_file_is_an_error_with_exit_code_2(project, capsys):
    code = cli.main(
        [
            "rename",
            "--workspace",
            str(project),
            "--file",
            "nope.py",
            "--at",
            "1:1",
            "--new-name",
            "n",
        ]
    )
    assert code == cli.EXIT_ERROR
    assert "nope.py" in capsys.readouterr().err


@pytest.mark.parametrize(
    "file, other_file, code",
    [
        ("app.py", {"broken.py": "def (\n"}, "file-not-parseable"),
        ("app.py", {"src/app.py": "x = 1\n"}, "ambiguous-module-name"),
    ],
)
def test_an_error_with_a_code_is_a_json_result_with_json(
    project, capsys, file, other_file, code
):
    for path, text in other_file.items():
        (project / path).parent.mkdir(parents=True, exist_ok=True)
        (project / path).write_text(text, encoding="utf-8")
    arguments = ["--workspace", str(project), "--file", file, "--at", "1:1"]
    exit_code = cli.main(["rename", *arguments, "--new-name", "n", "--json"])
    assert exit_code == cli.EXIT_ERROR
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "refused"
    assert [reason["code"] for reason in result["reasons"]] == [code]


@pytest.mark.parametrize(
    "location, said",
    [
        (["--file", "nope.py", "--at", "1:1"], "nope.py is not a Python file"),
        (["--file", "../outside.py", "--at", "1:1"], "outside.py is not a Python file"),
        (["--file", "app.py", "--at", "99:1"], "99:1 is not a position in app.py"),
        (["--file", "app.py", "--at", "1:99"], "1:99 is not a position in app.py"),
    ],
)
def test_a_location_outside_the_workspace_is_a_mistake_not_a_refusal(
    project, capsys, location, said
):
    (project.parent / "outside.py").write_text("x = 1\n", encoding="utf-8")
    arguments = ["rename", "--workspace", str(project), *location, "--new-name", "n"]

    exit_code = cli.main([*arguments, "--json"])

    captured = capsys.readouterr()
    assert (exit_code, captured.out) == (cli.EXIT_ERROR, "")
    assert said in captured.err


def test_every_refactoring_but_rename_takes_allow_caller_info_changes(capsys):
    without = []
    for refactoring in REFACTORINGS:
        with pytest.raises(SystemExit):
            cli.main([refactoring.name, "--help"])
        if "--allow-caller-info-changes" not in capsys.readouterr().out:
            without.append(refactoring.name)
    assert without == ["rename"]


@pytest.mark.usefixtures("batch_switched_on")
def test_an_error_with_a_code_is_a_json_result_in_a_batch_with_json(project, capsys):
    (project / "broken.py").write_text("def (\n", encoding="utf-8")
    (project / "actions.jsonl").write_text("", encoding="utf-8")
    arguments = ["--workspace", str(project), str(project / "actions.jsonl")]
    assert cli.main(["batch", *arguments, "--json"]) == cli.EXIT_ERROR
    result = json.loads(capsys.readouterr().out)
    assert [reason["code"] for reason in result["reasons"]] == ["file-not-parseable"]


def test_bad_position_is_an_error_with_exit_code_2(project, capsys):
    code = cli.main(
        [
            "rename",
            "--workspace",
            str(project),
            "--file",
            "app.py",
            "--at",
            "one",
            "--new-name",
            "n",
        ]
    )
    assert code == cli.EXIT_ERROR


def test_preview_prints_a_diff_and_apply_writes(project, capsys, monkeypatch):
    """
    --- a/app.py
    +++ b/app.py
    @@ -1,2 +1,2 @@
    -count = 1
    -print(count)
    +total = 1
    +print(total)
    === app.py after --apply
    total = 1
    print(total)
    """
    edits = [
        TextEdit("app.py", Position(1, 1), Position(1, 6), "total"),
        TextEdit("app.py", Position(2, 7), Position(2, 12), "total"),
    ]
    replace_rename_with(monkeypatch, fake_rename(edits))
    arguments = [
        "rename",
        "--workspace",
        str(project),
        "--file",
        "app.py",
        "--at",
        "1:1",
        "--new-name",
        "total",
    ]
    assert cli.main(arguments) == cli.EXIT_SUCCESS
    preview = capsys.readouterr().out
    assert (project / "app.py").read_text() == "count = 1\nprint(count)\n"
    assert cli.main([*arguments, "--apply"]) == cli.EXIT_SUCCESS
    verify_inline(
        f"{preview}=== app.py after --apply\n{(project / 'app.py').read_text()}"
    )


def test_markers_in_the_file_select_instead_of_at(project, capsys, monkeypatch):
    (project / "app.py").write_bytes(b"count = 1\nprint(count)  # |count\n")
    replace_rename_with(monkeypatch, fake_rename([]))
    assert (
        cli.main(["rename", "--workspace", str(project), "--new-name", "total"])
        == cli.EXIT_SUCCESS
    )
    assert fake_rename.request.file == "app.py"
    assert fake_rename.request.position == Position(2, 7)
    cli.main(["rename", "--workspace", str(project), "--new-name", "total", "--apply"])
    assert (project / "app.py").read_text() == "count = 1\nprint(count)\n"


def test_without_selection_or_markers_is_an_error(project):
    assert (
        cli.main(["rename", "--workspace", str(project), "--new-name", "x"])
        == cli.EXIT_ERROR
    )


BATCH_PROGRAM = "def f(a, b):\n    return a - b\n"


def write_batch(tmp_path, *requests):
    (tmp_path / "app.py").write_bytes(BATCH_PROGRAM.encode())
    actions = tmp_path / "actions.jsonl"
    lines = []
    for column, new_name in requests:
        position = {"line": 1, "column": column}
        location = {"file": "app.py", "start": position, "end": position}
        lines.append(
            json.dumps(
                {
                    "refactoring": "rename",
                    "location": location,
                    "options": {"newName": new_name},
                }
            )
        )
    actions.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ["batch", "--workspace", str(tmp_path), str(actions)]


def test_a_warning_says_where(tmp_path, capsys):
    (tmp_path / "main.py").write_text("def total(price):\n    return price\n")

    exit_code = cli.main(
        ["rename", "--workspace", str(tmp_path), "--file", "main.py"]
        + ["--at", "1:5", "--new-name", "subtotal"]
    )

    assert exit_code == cli.EXIT_SUCCESS
    assert (
        "warning [visible-outside-workspace] (main.py:1:5): Code outside"
        in capsys.readouterr().err
    )


@pytest.mark.parametrize("flags", [["--apply"], ["--json"], ["--help"]])
def test_batch_is_switched_off(tmp_path, capsys, flags):
    arguments = write_batch(tmp_path, (7, "c"))
    assert cli.main([*arguments, *flags]) == cli.EXIT_ERROR
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "error: batch is switched off for now: run the refactorings one at a time."
        " Nothing was changed.\n"
    )
    assert (tmp_path / "app.py").read_text() == BATCH_PROGRAM


@pytest.mark.usefixtures("batch_switched_on")
def test_batch_previews_and_applies_a_swap(tmp_path, capsys):
    """
    --- a/app.py
    +++ b/app.py
    @@ -1,2 +1,2 @@
    -def f(a, b):
    -    return a - b
    +def f(b, a):
    +    return b - a
    === app.py after --apply
    def f(b, a):
        return b - a
    """
    arguments = write_batch(tmp_path, (7, "b"), (10, "a"))
    assert cli.main(arguments) == cli.EXIT_SUCCESS
    preview = capsys.readouterr().out
    assert (tmp_path / "app.py").read_text() == BATCH_PROGRAM
    assert cli.main([*arguments, "--apply"]) == cli.EXIT_SUCCESS
    verify_inline(
        f"{preview}=== app.py after --apply\n{(tmp_path / 'app.py').read_text()}"
    )


@pytest.mark.usefixtures("batch_switched_on")
def test_atomic_batch_with_a_conflict_applies_nothing(tmp_path, capsys):
    """
    line 2 (conflicts with line 1): refused [batch-semantic-conflict] (app.py:1:10): Together with line 1, the rename would change what a name refers to: app.py does not compile after the edits: duplicate parameter 'c' in function definition (app.py, line 1)
    """
    arguments = write_batch(tmp_path, (7, "c"), (10, "c"))
    assert cli.main([*arguments, "--apply"]) == cli.EXIT_REFUSED
    errors = capsys.readouterr().err
    assert (tmp_path / "app.py").read_text() == BATCH_PROGRAM
    verify_inline(with_the_error_wording_of_the_latest_python(errors))


@pytest.mark.usefixtures("batch_switched_on")
def test_best_effort_batch_applies_the_actions_without_conflict(tmp_path):
    arguments = write_batch(tmp_path, (7, "c"), (10, "c"))
    assert cli.main([*arguments, "--best-effort", "--apply"]) == cli.EXIT_REFUSED
    assert (tmp_path / "app.py").read_text() == "def f(c, b):\n    return c - b\n"


@pytest.mark.usefixtures("batch_switched_on")
def test_batch_json_prints_the_batch_result(tmp_path, capsys):
    """
    {
      "status": "partial",
      "edits": [
        {
          "file": "app.py",
          "start": {
            "line": 1,
            "column": 7
          },
          "end": {
            "line": 1,
            "column": 8
          },
          "newText": "c"
        },
        {
          "file": "app.py",
          "start": {
            "line": 2,
            "column": 12
          },
          "end": {
            "line": 2,
            "column": 13
          },
          "newText": "c"
        }
      ],
      "warnings": [
        {
          "code": "visible-outside-workspace",
          "message": "Code outside the workspace that uses app.f(a=...) would have to use the new name, c.",
          "location": {
            "file": "app.py",
            "start": {
              "line": 1,
              "column": 7
            },
            "end": {
              "line": 1,
              "column": 8
            }
          }
        }
      ],
      "results": [
        {
          "line": 1,
          "refactoring": "rename",
          "status": "success",
          "edits": [
            {
              "file": "app.py",
              "start": {
                "line": 1,
                "column": 7
              },
              "end": {
                "line": 1,
                "column": 8
              },
              "newText": "c"
            },
            {
              "file": "app.py",
              "start": {
                "line": 2,
                "column": 12
              },
              "end": {
                "line": 2,
                "column": 13
              },
              "newText": "c"
            }
          ],
          "warnings": [
            {
              "code": "visible-outside-workspace",
              "message": "Code outside the workspace that uses app.f(a=...) would have to use the new name, c.",
              "location": {
                "file": "app.py",
                "start": {
                  "line": 1,
                  "column": 7
                },
                "end": {
                  "line": 1,
                  "column": 8
                }
              }
            }
          ]
        },
        {
          "line": 2,
          "refactoring": "rename",
          "status": "refused",
          "reasons": [
            {
              "code": "batch-semantic-conflict",
              "message": "Together with line 1, the rename would change what a name refers to: app.py does not compile after the edits: duplicate parameter 'c' in function definition (app.py, line 1)",
              "location": {
                "file": "app.py",
                "start": {
                  "line": 1,
                  "column": 10
                },
                "end": {
                  "line": 1,
                  "column": 10
                }
              }
            }
          ],
          "conflictsWith": [
            1
          ]
        }
      ],
      "commit": {
        "subject": ". r Rename `f.a` -> `f.c`",
        "body": "Behavior-preserving Rename across 1 file(s) (2 edit(s)).\\nCode outside the workspace may be affected: warned visible-outside-workspace.",
        "trailer": "Refactor: rename python app.py:1:7 {\\"newName\\":\\"c\\"}\\nRefactor-Tool: riktig-py VERSION"
      }
    }
    """
    arguments = write_batch(tmp_path, (7, "c"), (10, "c"))
    flags = ["--best-effort", "--json", "--commit-message"]
    assert cli.main([*arguments, *flags]) == cli.EXIT_REFUSED
    printed = json.loads(capsys.readouterr().out)
    printed.pop("workspaceRoot", None)
    text = json.dumps(printed, indent=2).replace(VERSION, "VERSION")
    verify_inline(with_the_error_wording_of_the_latest_python(text))


@pytest.mark.usefixtures("batch_switched_on")
def test_batch_has_no_commit_in_the_json_result_unless_asked(tmp_path, capsys):
    arguments = write_batch(tmp_path, (7, "c"))
    assert cli.main([*arguments, "--json"]) == cli.EXIT_SUCCESS
    assert "commit" not in json.loads(capsys.readouterr().out)


@pytest.mark.usefixtures("batch_switched_on")
def test_batch_prints_the_commit_message_after_the_diff(tmp_path, capsys):
    arguments = write_batch(tmp_path, (7, "c"))
    assert cli.main([*arguments, "--commit-message"]) == cli.EXIT_SUCCESS
    printed = capsys.readouterr().out
    assert printed.index("+++ ") < printed.index(". r Rename `f.a` -> `f.c`\n")
    assert 'Refactor: rename python app.py:1:7 {"newName":"c"}\n' in printed


@pytest.mark.usefixtures("batch_switched_on")
def test_batch_with_a_bad_line_or_missing_file_is_an_error(tmp_path, capsys):
    arguments = write_batch(tmp_path, (7, "c"))
    (tmp_path / "actions.jsonl").write_text("{oops\n", encoding="utf-8")
    assert cli.main(arguments) == cli.EXIT_ERROR
    assert "line 1" in capsys.readouterr().err
    assert (
        cli.main([*arguments[:-1], str(tmp_path / "missing.jsonl")]) == cli.EXIT_ERROR
    )


def test_extract_variable_checks_the_pattern_and_applies(tmp_path):
    (tmp_path / "app.py").write_bytes(b"def f(a, b):\n    return a * b + 1\n")
    arguments = [
        "extract-variable",
        "--workspace",
        str(tmp_path),
        "--file",
        "app.py",
        "--range",
        "2:12-2:17",
    ]
    arguments += ["--new-name", "product", "--apply", "--experimental"]
    assert cli.main([*arguments, "--selection-pattern", "a \\+ b"]) == cli.EXIT_REFUSED
    assert cli.main([*arguments, "--selection-pattern", "a \\* b"]) == cli.EXIT_SUCCESS
    assert (
        tmp_path / "app.py"
    ).read_text() == "def f(a, b):\n    product = a * b\n    return product + 1\n"


def test_split_variable_applies(tmp_path):
    (tmp_path / "app.py").write_bytes(
        b"def f():\n    n = 1\n    n = n + 1\n    return n\n"
    )
    arguments = [
        "split-variable",
        "--workspace",
        str(tmp_path),
        "--file",
        "app.py",
        "--at",
        "3:5",
    ]
    arguments += ["--experimental", "--new-name", "m", "--apply"]
    assert cli.main(arguments) == cli.EXIT_SUCCESS
    assert (
        tmp_path / "app.py"
    ).read_text() == "def f():\n    n = 1\n    m = n + 1\n    return m\n"


def make_read_only(path):
    path.chmod(stat.S_IREAD)
    if os.access(str(path), os.W_OK):
        pytest.skip("this user can write to read-only files")


def link_directory(link, target):
    """A junction on Windows, where making a symbolic link needs a privilege, and a symbolic link elsewhere."""
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
        else:
            link.symlink_to(target, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"cannot link a directory here: {error}")


def test_apply_writes_nothing_when_a_file_cannot_be_written(tmp_path, capsys):
    (tmp_path / "a.py").write_text("def helper():\n    return 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text(
        "from a import helper\n\nprint(helper())\n", encoding="utf-8"
    )
    make_read_only(tmp_path / "b.py")
    arguments = [
        "rename",
        "--workspace",
        str(tmp_path),
        "--file",
        "a.py",
        "--at",
        "1:5",
        "--new-name",
        "h2",
        "--apply",
    ]
    assert cli.main(arguments) == cli.EXIT_ERROR
    assert "b.py" in capsys.readouterr().err
    assert (tmp_path / "a.py").read_text(
        encoding="utf-8"
    ) == "def helper():\n    return 1\n"


def test_apply_creates_no_target_when_a_file_cannot_be_written(tmp_path, capsys):
    order = 'class Order:\n    @staticmethod\n    def discount(amount):\n        return amount - 1\n\n    def label(self):\n        return "order"\n'
    (tmp_path / "order.py").write_text(order, encoding="utf-8")
    (tmp_path / "report.py").write_text(
        "from order import Order\n\nprint(Order.discount(3))\n", encoding="utf-8"
    )
    make_read_only(tmp_path / "report.py")
    arguments = [
        "move-static-member",
        "--workspace",
        str(tmp_path),
        "--file",
        "order.py",
        "--at",
        "3:9",
    ]
    arguments += [
        "--target",
        "pricing.Pricing",
        "--create-target",
        "--allow-import-changes",
        "--apply",
    ]
    assert cli.main(arguments) == cli.EXIT_ERROR
    assert "report.py" in capsys.readouterr().err
    assert (tmp_path / "order.py").read_text(encoding="utf-8") == order
    assert not (tmp_path / "pricing.py").exists()


def test_an_unexpected_exception_is_an_error_with_exit_code_2(
    project, capsys, monkeypatch
):
    def rename(request, workspace):
        raise KeyError("surprise")

    replace_rename_with(monkeypatch, rename)
    code = cli.main(
        [
            "rename",
            "--workspace",
            str(project),
            "--file",
            "app.py",
            "--at",
            "1:1",
            "--new-name",
            "n",
        ]
    )
    assert code == cli.EXIT_ERROR
    assert (
        capsys.readouterr().err
        == "error: riktig-py failed unexpectedly: KeyError: 'surprise'\n"
        f"This is a bug in riktig-py {VERSION}. To report it, run: riktig-py report-issue\n"
    )


@pytest.mark.usefixtures("batch_switched_on")
def test_an_unexpected_exception_in_a_batch_is_an_error_with_exit_code_2(
    tmp_path, capsys, monkeypatch
):
    def plan_rename(*_):
        raise KeyError("surprise")

    monkeypatch.setattr(batch, "plan_rename", plan_rename)
    code = cli.main(write_batch(tmp_path, (7, "c")))
    assert code == cli.EXIT_ERROR
    assert "KeyError" in capsys.readouterr().err


def test_a_long_expression_can_be_renamed(tmp_path):
    (tmp_path / "main.py").write_text(
        f"x = 1\nr = {' + '.join(['x'] * 2000)}\nprint(r)\n", encoding="utf-8"
    )
    arguments = [
        "rename",
        "--workspace",
        str(tmp_path),
        "--file",
        "main.py",
        "--at",
        "1:1",
        "--new-name",
        "y",
    ]
    assert cli.main([*arguments, "--apply"]) == cli.EXIT_SUCCESS
    assert (
        (tmp_path / "main.py")
        .read_text(encoding="utf-8")
        .startswith("y = 1\nr = y + y + ")
    )


def test_a_package_reached_through_a_directory_link_has_another_name(tmp_path, capsys):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "mod.py").write_text(
        "def f():\n    return 1\n", encoding="utf-8"
    )
    (tmp_path / "main.py").write_text(
        "import pkg_link.mod as m\n\nprint(m.f())\n", encoding="utf-8"
    )
    link_directory(tmp_path / "pkg_link", tmp_path / "pkg")
    code = cli.main(
        [
            "rename",
            "--workspace",
            str(tmp_path),
            "--file",
            "pkg/mod.py",
            "--at",
            "1:5",
            "--new-name",
            "g",
        ]
    )
    assert code == cli.EXIT_REFUSED
    assert "module-may-have-another-name" in capsys.readouterr().err


def test_a_link_to_the_workspace_gives_every_module_another_name(tmp_path, capsys):
    (tmp_path / "util.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "main.py").write_text(
        "from here.util import f\n\nprint(f())\n", encoding="utf-8"
    )
    (tmp_path / "here").mkdir()
    link_directory(tmp_path / "here" / "here", tmp_path)
    (tmp_path / "here" / "__init__.py").write_text("", encoding="utf-8")
    code = cli.main(
        [
            "rename",
            "--workspace",
            str(tmp_path),
            "--file",
            "util.py",
            "--at",
            "1:5",
            "--new-name",
            "g",
        ]
    )
    assert code == cli.EXIT_REFUSED
    assert "module-may-have-another-name" in capsys.readouterr().err
