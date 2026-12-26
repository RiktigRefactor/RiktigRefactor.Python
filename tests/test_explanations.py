"""`explain-refusal`, and that every code that the tool can return has an explanation."""

from __future__ import annotations

import ast
import json
import os
import re
from pathlib import Path

import pytest

from riktigrefactor.cli import main
from riktigrefactor.explanations import EXPLANATIONS, EXPLANATIONS_OF_BATCH, explain

REPOSITORY = Path(__file__).resolve().parents[1]
CODES_FILE = REPOSITORY / "refusal-codes.md"
ROW = re.compile(r"^\| `([a-z0-9-]+)` \| (.*) \|$", re.MULTILINE)


def codes_in_the_source():
    """The constants of the classes of codes, the constants of warnings, and literal codes."""
    codes = set()
    for path in (REPOSITORY / "src" / "riktigrefactor").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        constants = {
            target.id: node.value
            for node in tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name.endswith("Codes"):
                codes.update(
                    ast.literal_eval(statement.value)
                    for statement in node.body
                    if isinstance(statement, ast.Assign)
                    and not isinstance(statement.value, ast.Attribute)
                )
            elif isinstance(node, ast.Assign):
                codes.update(
                    ast.literal_eval(node.value)
                    for target in node.targets
                    if getattr(target, "id", "").endswith("_WARNING")
                    and target.id
                    != "KIND_OF_WARNING"  # has no annotation in the copy for Python 3.6
                )
            elif isinstance(node, ast.Call) and getattr(node.func, "id", None) in (
                "Reason",
                "RefactoringWarning",
                "RefusalError",
            ):
                first = node.args[0] if node.args else None
                if isinstance(first, ast.Name):
                    first = constants.get(first.id)
                if type(first).__name__ in ("Constant", "Str"):
                    codes.add(ast.literal_eval(first))
    return codes


def test_every_code_that_the_tool_can_return_has_an_explanation():
    codes = codes_in_the_source() - set(EXPLANATIONS_OF_BATCH)

    assert codes - set(EXPLANATIONS) == set(), "explain these in explanations.py"
    assert set(EXPLANATIONS) - codes == set(), "no code returns these"


def test_refusal_codes_file_lists_the_same_codes_and_meanings():
    text = CODES_FILE.read_text(encoding="utf-8")

    in_the_file = dict(ROW.findall(text))

    expected = {code: entry.meaning for code, entry in EXPLANATIONS.items()}
    if os.environ.get("RIKTIG_WRITE_EXPECTED"):
        for code, meaning in expected.items():
            row = f"| `{code}` | {meaning} |"
            if code in in_the_file:
                text = text.replace(f"| `{code}` | {in_the_file[code]} |", row)
            else:
                text += row + "\n"
        CODES_FILE.write_text(text, encoding="utf-8")
        in_the_file = dict(ROW.findall(text))
    assert in_the_file == expected


@pytest.mark.parametrize("code", sorted(EXPLANATIONS))
def test_an_explanation_says_what_it_means_and_what_to_do(code):
    explanation = explain(code)

    assert explanation["meaning"].endswith((".", ")"))
    assert explanation["nextSteps"]
    assert "](" not in explanation["meaning"]


def test_explain_refusal_prints_the_explanation(capsys):
    exit_code = main(["explain-refusal", "pattern-ambiguous"])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert output.startswith("pattern-ambiguous\n")
    assert "What to do:\n- Add the code before or after the target" in output


def test_explain_refusal_as_json(capsys):
    exit_code = main(["explain-refusal", "pattern-not-found", "--json"])

    explanation = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert explanation["code"] == "pattern-not-found"
    assert explanation["nextSteps"]


def test_explain_refusal_of_an_unknown_code_lists_the_codes(capsys):
    exit_code = main(["explain-refusal", "no-such-code"])

    error = capsys.readouterr().err
    assert exit_code == 2
    assert "binding-would-change" in error


def test_an_unknown_option_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["rename", "--new-name", "total", "--no-such-option"])

    error = capsys.readouterr().err
    assert exit_info.value.code == 2
    assert "unrecognized arguments: --no-such-option" in error
    assert "bug" not in error
