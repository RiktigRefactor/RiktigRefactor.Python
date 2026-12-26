"""Requests with `allOccurrences` (`--all`): what a refusal names and advises, and every way to give the option."""

import json
import re
import shlex
import sys

import pytest

from riktigrefactor import cli
from riktigrefactor.batch import BatchRequestError, parse_actions, run_actions_together
from riktigrefactor.workspace import Workspace

needs_f_strings = pytest.mark.skipif(
    sys.version_info < (3, 6), reason="new in Python 3.6"
)


SUM_WITH_A_CHANGE_IN_THE_MIDDLE = """\
def report(a, b, log):
    log(a + b)
    a = a * 2
    log(a + b)
    return a + b
"""


SUM_AS_A_FUNCTION = """\
def report(a, b, log):
    new = lambda a, b: a + b
    log(new(a, b))
    a = a * 2
    log(new(a, b))
    return new(a, b)
"""


def extract(directory, program, *arguments, refactoring="extract-variable"):
    path = directory / "app.py"
    path.write_text(program, encoding="utf-8")
    where = ["--workspace", str(directory), "--file", "app.py", "--experimental"]
    return cli.main([refactoring, *where, "--new-name", "new", *arguments])


def text_of(directory):
    return (directory / "app.py").read_text(encoding="utf-8")


def reasons(capsys):
    result = json.loads(capsys.readouterr().out)
    return [
        (r["code"], r["location"]["start"]["line"], r["location"]["start"]["column"])
        for r in result["reasons"]
    ]


@pytest.mark.parametrize(
    ("program", "says"),
    [
        ("def f(x):\n    return 7 + x\n", "the selection is the only occurrence in the function"),
        ("def f(x):\n    return 7 + 7\n", "all 2 occurrences in the function"),
    ],
)  # fmt: skip
def test_the_command_says_how_many_occurrences_it_replaced(
    tmp_path, capsys, program, says
):
    assert extract(tmp_path, program, "--range", "2:12-2:13", "--all") == 0
    assert says in capsys.readouterr().err


def test_the_result_has_the_number_of_occurrences(tmp_path, capsys):
    program = "def f():\n    return 7\n\n\ndef g(x):\n    return x - 7\n"
    arguments = ["--range", "2:12-2:13", "--all", "--json"]
    assert extract(tmp_path, program, *arguments, refactoring="extract-constant") == 0
    assert json.loads(capsys.readouterr().out)["replacedOccurrences"] == 2


def test_the_number_of_occurrences_is_only_there_for_all(tmp_path, capsys):
    program = "def f():\n    return 7\n"
    assert extract(tmp_path, program, "--range", "2:12-2:13", "--json") == 0
    assert "replacedOccurrences" not in json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("refactoring", ["extract-variable", "extract-constant"])
@pytest.mark.parametrize(
    ("program", "arguments"),
    [
        ("def f():\n    return 7 + 7\n", ["--range", "2:12-2:13", "--also", "2:16-2:17"]),
        ("def f():\n    return 7 + 7\n", ["--range", "2:12-2:13", "--also-selection-pattern", r"\+ (7)"]),
        ("def f():\n    return 7 + 7  # [7]#1 # additionalOccurrences: [7]#2\n", []),
    ],
)  # fmt: skip
def test_all_and_some_occurrences_exclude_each_other(
    tmp_path, capsys, refactoring, program, arguments
):
    arguments = [*arguments, "--all", "--apply"]
    exit_code = extract(tmp_path, program, *arguments, refactoring=refactoring)
    assert exit_code == cli.EXIT_ERROR
    assert "cannot be combined" in capsys.readouterr().err
    assert text_of(tmp_path) == program


def action(pattern, refactoring="extract-variable", **options):
    location = {"file": "app.py", "selectionPattern": pattern}
    return {"refactoring": refactoring, "location": location, "options": options}


def run_actions(program, *requests):
    workspace = Workspace.from_texts("/project", {"app.py": program})
    text = "\n".join(json.dumps(request) for request in requests)
    result = run_actions_together(
        parse_actions(text, workspace), workspace, allow_experimental=True
    )
    return result, workspace.apply_edits(result.edits).get("app.py")


@pytest.mark.parametrize(
    "options",
    [
        {"additionalOccurrences": [{"selectionPattern": r"\+ (7)"}], "allOccurrences": True},
        {"allOccurrences": "yes"},
    ],
)  # fmt: skip
def test_a_mistake_in_a_request_is_no_refusal(options):
    with pytest.raises(BatchRequestError):
        run_actions("def f():\n    return 7 + 7\n", action("return (7)", newName="new", **options))  # fmt: skip


def test_a_batch_replaces_all_occurrences_beside_a_rename():
    result, text = run_actions(
        "def f(size, log):\n    log(size)\n    log(size)\n",
        action(r"log\((size)\)\n    log", newName="new", allOccurrences=True),
        action(r"f\((size)", "rename", newName="length"),
    )
    assert text == "def f(length, log):\n    new = length\n    log(new)\n    log(new)\n"
    assert result.to_json()["results"][0]["replacedOccurrences"] == 2


def test_the_commit_message_has_the_option(tmp_path, capsys):
    program = "def f():\n    return 7 + 7\n"
    extract(tmp_path, program, "--range", "2:12-2:13", "--all", "--commit-message")
    trailer = 'app.py:2:12-2:13 {"allOccurrences":true,"newName":"new"}'
    assert trailer in capsys.readouterr().out


@needs_f_strings
def test_a_refusal_names_every_occurrence_that_cannot_be_replaced(tmp_path, capsys):
    program = """\
def f(size, log):
    log(size)
    if log:
        log(size)
    log(f"{size}")
    log([size for _ in log])
    size = 3
    return lambda: size
"""
    arguments = ["--range", "4:13-4:17", "--all", "--json"]
    assert extract(tmp_path, program, *arguments) == cli.EXIT_REFUSED
    assert reasons(capsys) == [
        ("occurrence-not-supported", 5, 12),
        ("occurrence-not-supported", 6, 10),
        ("expression-not-stable", 7, 5),
        ("occurrence-not-supported", 8, 20),
    ]


CHANGED_AFTER_TWO = """\
def f(prices):
    a = sum(prices)
    b = sum(prices)
    prices[0] = 0
    return sum(prices)
"""


def test_only_all_refuses_a_visible_change_of_an_object(tmp_path, capsys):
    selection = ["--range", "2:9-2:20", "--allow-fewer-evaluations"]
    assert extract(tmp_path, CHANGED_AFTER_TWO, *selection, "--all", "--json") == 1
    assert reasons(capsys) == [("expression-not-stable", 4, 5)]
    also = ["--also", "3:9-3:20", "--also", "5:12-5:23"]
    assert extract(tmp_path, CHANGED_AFTER_TWO, *selection, *also) == 0


def test_the_advised_options_stop_before_a_visible_change_of_an_object(
    tmp_path, capsys
):
    selection = ["--range", "2:9-2:20", "--allow-fewer-evaluations"]
    assert extract(tmp_path, CHANGED_AFTER_TWO, *selection, "--all") == 1
    assert also_advised(capsys) == ["--also", "3:9-3:20"]


def also_advised(capsys):
    advice = capsys.readouterr().err
    return shlex.split(re.search(r"give `([^`]*)`", advice).group(1))


def test_the_advised_options_replace_the_occurrences_that_are_safe(tmp_path, capsys):
    program = "def f(size, log):\n    log(size)\n    log(size)\n    log(lambda: size)\n"
    selection = ["--range", "3:9-3:13"]
    assert extract(tmp_path, program, *selection, "--all") == cli.EXIT_REFUSED
    advised = also_advised(capsys)
    assert advised == ["--range", "2:9-2:13", "--also", "3:9-3:13"]
    assert extract(tmp_path, program, *advised, "--apply") == 0
    assert text_of(tmp_path) == (
        "def f(size, log):\n    new = size\n    log(new)\n    log(new)\n    log(lambda: size)\n"
    )


def test_the_advised_options_for_a_constant_leave_out_what_is_refused(tmp_path, capsys):
    program = 'def f(kind: "a" = "a"):\n    return "a" + kind\n'
    selection = ["--range", "2:12-2:15"]
    refactoring = "extract-constant"
    assert extract(tmp_path, program, *selection, "--all", refactoring=refactoring) == 1
    also = also_advised(capsys)
    assert also == ["--also", "1:19-1:22"]
    assert extract(tmp_path, program, *selection, *also, refactoring=refactoring) == 0


def command_advised(capsys):
    advice = capsys.readouterr().err
    return shlex.split(re.search(r"`riktig-py (extract-iife[^`]*)`", advice).group(1))


@pytest.mark.parametrize(
    ("program", "selection", "after"),
    [
        (
            SUM_WITH_A_CHANGE_IN_THE_MIDDLE,
            "4:9-4:14",
            """\
def report(a, b, log):
    new = lambda a, b: a + b
    log(new(a, b))
    a = a * 2
    log(new(a, b))
    return new(a, b)
""",
        ),
        (
            "def f(a, b):\n    if b:\n        return a + b\n    return 1 + (a + b)\n",
            "3:16-3:21",
            "def f(a, b):\n    new = lambda a, b: a + b\n    if b:\n        return new(a, b)\n    return 1 + (new(a, b))\n",
        ),
    ],
    ids=["changed in the middle", "other branch"],
)
def test_the_advised_command_gives_one_function_that_every_occurrence_calls(
    tmp_path, capsys, program, selection, after
):
    assert extract(tmp_path, program, "--range", selection, "--all") == 1
    assert cli.main([*command_advised(capsys), "--apply"]) == 0
    assert "occurrences in the function" in capsys.readouterr().err
    assert text_of(tmp_path) == after


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("def mean(xs):\n    new = sum(xs)\n    return new / 2\n", ""),
        ("", "def call(new):\n    return new(1, 2)\n"),
        ("class Report:\n    new = 0\n", "x = Report.new\n"),
        ("def call(a, b):\n    new = max\n    return new(a, b)\n", ""),
    ],
    ids=["variable", "called parameter", "class attribute", "called variable"],
)
def test_the_name_of_the_function_may_mean_something_else_elsewhere(
    tmp_path, capsys, before, after
):
    program = f"{before}{SUM_WITH_A_CHANGE_IN_THE_MIDDLE}{after}"
    line = before.count("\n") + 2
    assert extract(tmp_path, program, "--range", f"{line}:9-{line}:14", "--all") == 1
    assert cli.main([*command_advised(capsys), "--apply"]) == 0
    assert text_of(tmp_path) == before + SUM_AS_A_FUNCTION + after


@pytest.mark.parametrize(
    "arguments", [["--all"], ["--new-name", "add"]], ids=["no name", "only a name"]
)
def test_extract_iife_takes_a_name_only_with_all(tmp_path, capsys, arguments):
    path = tmp_path / "app.py"
    path.write_text(SUM_WITH_A_CHANGE_IN_THE_MIDDLE, encoding="utf-8")
    where = ["--workspace", str(tmp_path), "--file", "app.py", "--range", "4:9-4:14"]
    assert cli.main(["extract-iife", *where, *arguments]) == cli.EXIT_ERROR
    assert "go together" in capsys.readouterr().err


def test_a_refused_function_names_every_occurrence_that_cannot_call_it(
    tmp_path, capsys
):
    program = """\
def f(a, log):
    log([len(a) for _ in log])
    log(len(a))
    del a
    log(len(a))
    return lambda: len(a)
"""
    path = tmp_path / "app.py"
    path.write_text(program, encoding="utf-8")
    where = ["--workspace", str(tmp_path), "--file", "app.py", "--range", "3:9-3:15"]
    arguments = [*where, "--all", "--new-name", "size", "--json"]
    assert cli.main(["extract-iife", *arguments]) == cli.EXIT_REFUSED
    assert reasons(capsys) == [
        ("occurrence-not-supported", 2, 10),
        ("possibly-unbound-variable", 5, 9),
        ("occurrence-not-supported", 6, 20),
    ]


@pytest.mark.parametrize(
    "program",
    [
        "def f(a, b, c):\n    c(a + b)\n    a = 1\n    return lambda: a + b\n",
        pytest.param(
            "def f(a, b, c):\n    c(a + b)\n    a = 1\n    c(a + b, f'{a + b}')\n",
            marks=needs_f_strings,
        ),
        "def f(a, b, c):\n    c(a)\n    a = b\n    c(a)\n",
    ],
    ids=["nested function", "f-string", "only a name"],
)
def test_a_function_is_not_advised_where_it_does_not_help(tmp_path, capsys, program):
    pattern = r"return (a \+ b)|c\((a(?: \+ b)?)[,)]"
    match = re.search(pattern, program)
    group = match.lastindex
    before = program[: match.start(group)]
    line, column = before.count("\n") + 1, len(before.rsplit("\n", 1)[1]) + 1
    selection = f"{line}:{column}-{line}:{column + len(match.group(group))}"
    assert extract(tmp_path, program, "--range", selection, "--all") == 1
    assert "extract-iife" not in capsys.readouterr().err


@needs_f_strings
def test_a_selection_in_the_text_of_an_f_string_is_refused(tmp_path):
    program = 'def f(x):\n    return f"abc{x}"\n'
    assert extract(tmp_path, program, "--range", "2:14-2:17", "--all") == 1
