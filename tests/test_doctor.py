import json
import shutil
import subprocess
from pathlib import Path

import pytest
from inline_approval import verify_inline
from running_python import NAME_OF_RUNNING_VERSION

from riktigrefactor import cli, doctor
from riktigrefactor.version import VERSION

INTERPRETER = "Python 3.15.0 (/usr/bin/python3)"


def registry_with(**dist_tags):
    def fetch_dist_tags(environment):
        return dist_tags

    return fetch_dist_tags


def unreachable_registry(environment):
    raise OSError("getaddrinfo failed")


def report_for(
    tmp_path,
    workspace=None,
    environment=None,
    fetch_dist_tags=None,
    working_directory=None,
):
    if fetch_dist_tags is None:
        fetch_dist_tags = registry_with(latest=VERSION)
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return doctor.build_report(
        workspace_argument=None if workspace is None else str(workspace),
        environment={} if environment is None else environment,
        working_directory=working_directory or tmp_path,
        home_directory=home,
        fetch_dist_tags=fetch_dist_tags,
        interpreter=INTERPRETER,
    )


def text_of(report, tmp_path):
    text = doctor.describe(report)
    text = text.replace(report["tool"]["operatingSystem"], "Windows 10.0.26300")
    text = text.replace(report["tool"]["runtime"] + "\n", "Python 3.15.0\n", 1)
    running = f"against: {NAME_OF_RUNNING_VERSION},"
    text = text.replace(running, "against: 3.15,")
    for path in (tmp_path.resolve(), tmp_path):
        text = text.replace(str(path), "<tmp>")
    return text.replace("\\", "/")


def make_git_repository(directory):
    subprocess.run(["git", "init", "-q", str(directory)], check=True)  # noqa: S607


@pytest.fixture
def project(tmp_path):
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "app.py").write_text("count = 1\n", encoding="utf-8")
    return workspace


@pytest.fixture(autouse=True)
def no_real_environment(monkeypatch):
    for variable in ("CLAUDECODE", "CLAUDE_CONFIG_DIR", "CI", "NO_UPDATE_NOTIFIER"):
        monkeypatch.delenv(variable, raising=False)


def test_a_good_workspace_in_a_git_repository(tmp_path, project):
    """
    Tool: riktig-py VERSION
      Windows 10.0.26300
      Python 3.15.0
    Newer version: 9.0.0 is available; this is VERSION. Update with: npm install --global riktig-py@latest
    Workspace: <tmp>/project loads with Python 3.15.0 (/usr/bin/python3); 1 Python file(s)
    Python to check against: 3.15, from the tests
    Refactorings:
      rename
      move-to-module-level [experimental]
      inline-variable [experimental]
      split-variable [experimental]
      convert-to-instance-method [experimental]
      remove-dead-assignment [experimental]
      return-from-each-branch [experimental]
      replace-parameter-with-value [experimental]
      introduce-parameter [experimental]
      remove-unused-returned-value [experimental]
      reorder-parameters [experimental]
      add-type-annotation [experimental]
      change-type-annotation [experimental]
      unroll-loop [experimental]
      simplify-constant-condition [experimental]
      remove-unused-import [experimental]
      introduce-guard-clause [experimental]
      split-and-condition [experimental]
      join-nested-ifs [experimental]
      consolidate-duplicate-conditional-fragments [experimental]
      move-statement-into-branches [experimental]
      chain-exclusive-ifs [experimental]
      collapse-else-if [experimental]
      expand-else-if [experimental]
      introduce-empty-conditional [experimental]
      remove-empty-conditional [experimental]
      replace-condition-with-known-value [experimental]
      replace-duplicate-function [experimental]
      move-to-module [experimental]
      extract-object-from-arguments [experimental]
      inline-function [experimental]
      extract-iife
      extract-method
      extract-generator [experimental]
      extract-constant [experimental]
      extract-variable [experimental]
      make-method-static [experimental]
      move-static-member
      change-comment [experimental]
      remove-comment [experimental]
    Git: git is on the path, and the workspace is in the repository at <tmp>/project
    Skill: not found in .claude/skills/ of the current directory up to the git root, or in the user's Claude Code directory.
      Claude Code may still have the skill from a place doctor cannot see, such as a plugin.
      To install it, run: riktig-py install
    """
    make_git_repository(project)
    report = report_for(
        tmp_path,
        project,
        {"CLAUDECODE": "1"},
        registry_with(latest="9.0.0"),
    )
    verify_inline(text_of(report, tmp_path).replace(VERSION, "VERSION"))
    assert doctor.exit_code_for(report) == 0


def test_without_a_workspace_the_workspace_and_git_checks_are_skipped(tmp_path):
    report = report_for(tmp_path)
    assert report["workspace"] == {"status": "skipped", "reason": "no --workspace"}
    assert report["git"] == {"status": "skipped", "reason": "no --workspace"}
    assert "Workspace: not checked (no --workspace)" in text_of(report, tmp_path)
    assert doctor.exit_code_for(report) == 0


def test_a_workspace_that_does_not_exist_does_not_load(tmp_path):
    report = report_for(tmp_path, tmp_path / "missing")
    assert report["workspace"]["status"] == "failed"
    assert "refusalCode" not in report["workspace"]
    assert "missing does not exist." in text_of(report, tmp_path)
    assert doctor.exit_code_for(report) == 1


def test_a_workspace_that_cannot_be_read_does_not_load(tmp_path, project):
    (project / "broken.py").write_text("def (:\n", encoding="utf-8")
    report = report_for(tmp_path, project)
    assert report["workspace"]["refusalCode"] == "file-not-parseable"
    assert doctor.exit_code_for(report) == 1


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_a_workspace_outside_a_git_repository_is_reported_without_failing(
    tmp_path, project, monkeypatch
):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    report = report_for(tmp_path, project)
    assert report["git"]["status"] == "no-repository"
    assert "the workspace is not in a git repository" in text_of(report, tmp_path)
    assert doctor.exit_code_for(report) == 0


def test_git_missing_from_the_path_is_reported(tmp_path, project, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    report = report_for(tmp_path, project)
    assert report["git"]["status"] == "no-git"
    assert "git is not on the path" in text_of(report, tmp_path)


def test_a_newer_version_is_reported_but_does_not_change_the_exit_code(tmp_path):
    report = report_for(tmp_path, fetch_dist_tags=registry_with(latest="99.0.0"))
    assert report["newerVersion"] == {
        "status": "newer",
        "version": "99.0.0",
        "tag": "latest",
    }
    assert (
        f"99.0.0 is available; this is {VERSION}. "
        "Update with: npm install --global riktig-py@latest"
    ) in text_of(report, tmp_path)
    assert doctor.exit_code_for(report) == 0


def test_an_unreachable_registry_is_reported_but_does_not_change_the_exit_code(
    tmp_path,
):
    report = report_for(tmp_path, fetch_dist_tags=unreachable_registry)
    assert report["newerVersion"]["status"] == "error"
    assert "could not check: OSError: getaddrinfo failed" in text_of(report, tmp_path)
    assert doctor.exit_code_for(report) == 0


@pytest.mark.parametrize(
    "variable", ["CI", "NO_UPDATE_NOTIFIER", "RIKTIG_NO_UPDATE_CHECK"]
)
def test_the_newer_version_check_is_skipped_like_the_launchers(tmp_path, variable):
    report = report_for(
        tmp_path, environment={variable: "1"}, fetch_dist_tags=unreachable_registry
    )
    assert report["newerVersion"] == {
        "status": "skipped",
        "reason": f"{variable} is set",
    }


def test_a_prerelease_is_compared_with_latest_and_next(tmp_path):
    from riktigrefactor.newer_version import NewerVersion, newer_version

    assert newer_version(
        "0.2.0-ci.3", {"latest": "0.2.0", "next": "0.3.0-ci.1"}
    ) == NewerVersion("next", "0.3.0-ci.1")
    assert newer_version("0.2.0", {"latest": "0.2.0", "next": "0.3.0-ci.1"}) is None
    assert newer_version("0.1.1", {"latest": "garbage"}) is None


def test_a_prerelease_in_the_old_form_is_ignored():
    from riktigrefactor.newer_version import newer_version

    assert newer_version("0.2.0-ci.1", {"next": "0.2.1-main.224"}) is None


def test_a_skill_is_skipped_when_not_running_under_claude_code(tmp_path):
    report = report_for(tmp_path, environment={"CLAUDECODE": "0"})
    assert report["skill"] == {
        "status": "skipped",
        "reason": "not running under Claude Code",
    }


def install_skill(claude_directory):
    skill = claude_directory / "skills" / "riktig-py" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: riktig-py\n---\n", encoding="utf-8")
    return skill


def test_a_skill_is_not_found_and_install_is_suggested(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    report = report_for(tmp_path, environment={"CLAUDECODE": "1"})
    assert report["skill"] == {"status": "not-found", "found": []}
    text = text_of(report, tmp_path)
    assert "Claude Code may still have the skill from a place doctor cannot see" in text
    assert "riktig-py install" in text
    assert doctor.exit_code_for(report) == 0


def test_a_skill_is_found_in_each_directory_up_to_the_git_root(tmp_path):
    repository = tmp_path / "repository"
    working_directory = repository / "packages" / "app"
    working_directory.mkdir(parents=True)
    make_git_repository(repository)
    in_repository = install_skill(repository / ".claude")
    in_working_directory = install_skill(working_directory / ".claude")
    above_the_repository = install_skill(tmp_path / ".claude")
    report = report_for(
        tmp_path,
        environment={"CLAUDECODE": "1"},
        working_directory=working_directory,
    )
    assert report["skill"]["status"] == "found"
    assert [Path(path) for path in report["skill"]["found"]] == [
        in_working_directory.resolve(),
        in_repository.resolve(),
    ]
    assert above_the_repository.exists()


def test_a_skill_is_found_in_the_users_directory_or_the_configured_one(tmp_path):
    in_home = install_skill(tmp_path / "home" / ".claude")
    report = report_for(tmp_path, environment={"CLAUDECODE": "1"})
    assert [Path(path) for path in report["skill"]["found"]] == [in_home]
    configured = install_skill(tmp_path / "configured")
    report = report_for(
        tmp_path,
        environment={
            "CLAUDECODE": "1",
            "CLAUDE_CONFIG_DIR": str(tmp_path / "configured"),
        },
    )
    assert [Path(path) for path in report["skill"]["found"]] == [configured]


def run_doctor(arguments, capsys, monkeypatch, tmp_path, registry=None):
    monkeypatch.setattr(
        cli.newer_version, "fetch_dist_tags", registry or registry_with(latest=VERSION)
    )
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.chdir(str(tmp_path))
    code = cli.main(["doctor", *arguments])
    return code, capsys.readouterr()


def test_the_command_prints_the_report_and_exits_with_0(
    tmp_path, project, capsys, monkeypatch
):
    code, captured = run_doctor(
        ["--workspace", str(project)], capsys, monkeypatch, tmp_path
    )
    assert code == cli.EXIT_SUCCESS
    assert captured.out.startswith(f"Tool: riktig-py {VERSION}\n")
    assert "Workspace: " in captured.out
    assert captured.err == ""


def test_the_command_exits_with_1_when_the_workspace_does_not_load(
    tmp_path, capsys, monkeypatch
):
    code, captured = run_doctor(
        ["--workspace", str(tmp_path / "missing")], capsys, monkeypatch, tmp_path
    )
    assert code == cli.EXIT_REFUSED
    assert "missing does not exist." in captured.out


def test_json_prints_the_same_report(tmp_path, project, capsys, monkeypatch):
    code, captured = run_doctor(
        ["--workspace", str(project), "--json"], capsys, monkeypatch, tmp_path
    )
    report = json.loads(captured.out)
    assert code == cli.EXIT_SUCCESS
    assert report["tool"]["version"] == VERSION
    assert report["workspace"]["status"] == "loaded"
    assert report["newerVersion"]["status"] in ("up-to-date", "skipped")
    assert {"name": "rename", "experimental": False} in report["refactorings"]
    assert report["skill"]["status"] == "skipped"


def test_help_lists_doctor(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "doctor" in capsys.readouterr().out
