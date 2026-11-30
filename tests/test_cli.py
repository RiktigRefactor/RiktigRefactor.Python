import json
from dataclasses import replace

import pytest

from inline_approval import verify_inline
from riktigrefactor import cli
from riktigrefactor.protocol import Position, Refused, Success, TextEdit


@pytest.fixture
def project(tmp_path):
    (tmp_path / "app.py").write_text("count = 1\nprint(count)\n", encoding="utf-8", newline="")
    return tmp_path


def replace_rename_with(monkeypatch, run):
    monkeypatch.setitem(cli.REFACTORINGS_BY_NAME, "rename", replace(cli.REFACTORINGS_BY_NAME["rename"], run=run))


def fake_rename(edits):
    def rename(request, workspace):
        fake_rename.request = request
        return Success(workspace.root_text, tuple(edits))

    return rename


def test_a_refusal_has_exit_code_1(project, capsys):
    code = cli.main(["rename", "--workspace", str(project), "--file", "app.py", "--at", "1:9", "--new-name", "n"])
    assert code == cli.EXIT_REFUSED
    assert "no-symbol" in capsys.readouterr().err


def test_json_prints_the_protocol_result(project, capsys):
    code = cli.main(
        ["extract-iife", "--workspace", str(project), "--file", "app.py", "--range", "1:1-1:6", "--json"]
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
    (tmp_path / "app.py").write_text("def f(a, b):\n    return a + b\n", encoding="utf-8", newline="")
    arguments = ["extract-iife", "--workspace", str(tmp_path), "--file", "app.py", "--range", "2:12-2:17"]
    assert cli.main(arguments) == cli.EXIT_SUCCESS
    preview = capsys.readouterr().out
    assert cli.main([*arguments, "--apply"]) == cli.EXIT_SUCCESS
    verify_inline(f"{preview}=== app.py after --apply\n{(tmp_path / 'app.py').read_text()}")


def test_unknown_file_is_an_error_with_exit_code_2(project, capsys):
    code = cli.main(["rename", "--workspace", str(project), "--file", "nope.py", "--at", "1:1", "--new-name", "n"])
    assert code == cli.EXIT_ERROR
    assert "nope.py" in capsys.readouterr().err


def test_bad_position_is_an_error_with_exit_code_2(project, capsys):
    code = cli.main(["rename", "--workspace", str(project), "--file", "app.py", "--at", "one", "--new-name", "n"])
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
    arguments = ["rename", "--workspace", str(project), "--file", "app.py", "--at", "1:1", "--new-name", "total"]
    assert cli.main(arguments) == cli.EXIT_SUCCESS
    preview = capsys.readouterr().out
    assert (project / "app.py").read_text() == "count = 1\nprint(count)\n"
    assert cli.main([*arguments, "--apply"]) == cli.EXIT_SUCCESS
    verify_inline(f"{preview}=== app.py after --apply\n{(project / 'app.py').read_text()}")


def test_markers_in_the_file_select_instead_of_at(project, capsys, monkeypatch):
    (project / "app.py").write_text("count = 1\nprint(count)  # |count\n", encoding="utf-8", newline="")
    replace_rename_with(monkeypatch, fake_rename([]))
    assert cli.main(["rename", "--workspace", str(project), "--new-name", "total"]) == cli.EXIT_SUCCESS
    assert fake_rename.request.file == "app.py"
    assert fake_rename.request.position == Position(2, 7)
    cli.main(["rename", "--workspace", str(project), "--new-name", "total", "--apply"])
    assert (project / "app.py").read_text() == "count = 1\nprint(count)\n"


def test_without_selection_or_markers_is_an_error(project):
    assert cli.main(["rename", "--workspace", str(project), "--new-name", "x"]) == cli.EXIT_ERROR


BATCH_PROGRAM = "def f(a, b):\n    return a - b\n"


def write_batch(tmp_path, *requests):
    (tmp_path / "app.py").write_text(BATCH_PROGRAM, encoding="utf-8", newline="")
    actions = tmp_path / "actions.jsonl"
    lines = []
    for column, new_name in requests:
        position = {"line": 1, "column": column}
        location = {"file": "app.py", "start": position, "end": position}
        lines.append(json.dumps({"refactoring": "rename", "location": location, "options": {"newName": new_name}}))
    actions.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ["batch", "--workspace", str(tmp_path), str(actions)]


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
    verify_inline(f"{preview}=== app.py after --apply\n{(tmp_path / 'app.py').read_text()}")


def test_atomic_batch_with_a_conflict_applies_nothing(tmp_path, capsys):
    """
    line 2 (conflicts with line 1): refused [batch-semantic-conflict] (app.py:1:10): Together with line 1, the rename would change what a name refers to: app.py does not compile after the edits: duplicate parameter 'c' in function definition (app.py, line 1)
    """
    arguments = write_batch(tmp_path, (7, "c"), (10, "c"))
    assert cli.main([*arguments, "--apply"]) == cli.EXIT_REFUSED
    errors = capsys.readouterr().err
    assert (tmp_path / "app.py").read_text() == BATCH_PROGRAM
    verify_inline(errors)


def test_best_effort_batch_applies_the_actions_without_conflict(tmp_path):
    arguments = write_batch(tmp_path, (7, "c"), (10, "c"))
    assert cli.main([*arguments, "--best-effort", "--apply"]) == cli.EXIT_REFUSED
    assert (tmp_path / "app.py").read_text() == "def f(c, b):\n    return c - b\n"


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
      "warnings": [],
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
          "warnings": []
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
      ]
    }
    """
    arguments = write_batch(tmp_path, (7, "c"), (10, "c"))
    assert cli.main([*arguments, "--best-effort", "--json"]) == cli.EXIT_REFUSED
    printed = json.loads(capsys.readouterr().out)
    printed.pop("workspaceRoot", None)
    verify_inline(json.dumps(printed, indent=2))


def test_batch_with_a_bad_line_or_missing_file_is_an_error(tmp_path, capsys):
    arguments = write_batch(tmp_path, (7, "c"))
    (tmp_path / "actions.jsonl").write_text("{oops\n", encoding="utf-8")
    assert cli.main(arguments) == cli.EXIT_ERROR
    assert "line 1" in capsys.readouterr().err
    assert cli.main([*arguments[:-1], str(tmp_path / "missing.jsonl")]) == cli.EXIT_ERROR


def test_extract_variable_checks_the_pattern_and_applies(tmp_path):
    (tmp_path / "app.py").write_text("def f(a, b):\n    return a * b + 1\n", encoding="utf-8", newline="")
    arguments = ["extract-variable", "--workspace", str(tmp_path), "--file", "app.py", "--range", "2:12-2:17"]
    arguments += ["--new-name", "product", "--apply"]
    assert cli.main([*arguments, "--selection-pattern", "a \\+ b"]) == cli.EXIT_REFUSED
    assert cli.main([*arguments, "--selection-pattern", "a \\* b"]) == cli.EXIT_SUCCESS
    assert (tmp_path / "app.py").read_text() == "def f(a, b):\n    product = a * b\n    return product + 1\n"


def test_split_variable_applies(tmp_path):
    (tmp_path / "app.py").write_text("def f():\n    n = 1\n    n = n + 1\n    return n\n", encoding="utf-8", newline="")
    arguments = ["split-variable", "--workspace", str(tmp_path), "--file", "app.py", "--at", "3:5"]
    assert cli.main([*arguments, "--new-name", "m", "--apply"]) == cli.EXIT_SUCCESS
    assert (tmp_path / "app.py").read_text() == "def f():\n    n = 1\n    m = n + 1\n    return m\n"
