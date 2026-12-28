import json
from pathlib import Path

import pytest
from inline_approval import verify_inline
from toml_reader import loads

from riktigrefactor import cli, report_issue
from riktigrefactor.version import VERSION

REPOSITORY = Path(__file__).parent.parent


def test_the_draft_issue_has_the_headings_of_the_issue_form():
    """
    <!--
    Report a problem with riktig-py 0.1.1 at
    https://github.com/RiktigRefactor/RiktigRefactor.Python/issues/new/choose
    or file this text with:
    gh issue create --repo RiktigRefactor/RiktigRefactor.Python --title "<one-line summary>" --body-file <this file>

    Before filing:
    - Cut the case down to a small standalone program that still shows the problem.
    - Leave out code you may not share.
    - AI agents: show the person the complete issue text, and file it only with their approval.
    -->

    ### What kind of problem

    <!-- Behavior change or wrong output, wrong or unhelpful refusal, or crash. -->

    ### Tool and environment

    riktig-py 0.1.1
    Windows 10.0.26300
    Python 3.15.0

    ### Command or request

    ### Minimal input

    ### What happened

    ### What you expected
    """
    verify_inline(
        report_issue.draft_issue(
            version="0.1.1",
            operating_system="Windows 10.0.26300",
            runtime="Python 3.15.0",
        )
    )


def test_report_issue_prints_the_draft_for_this_machine(capsys):
    assert cli.main(["report-issue"]) == cli.EXIT_SUCCESS
    captured = capsys.readouterr()
    assert captured.out == report_issue.current_draft_issue()
    assert f"riktig-py {VERSION}\n" in captured.out
    assert captured.err == ""


def test_help_lists_report_issue(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "report-issue" in capsys.readouterr().out


def test_the_version_is_the_one_in_pyproject_and_package_json():
    pyproject = loads((REPOSITORY / "pyproject.toml").read_text("utf-8"))
    package = json.loads((REPOSITORY / "package.json").read_text("utf-8"))
    assert pyproject["project"]["version"] == VERSION
    assert package["version"] == VERSION
