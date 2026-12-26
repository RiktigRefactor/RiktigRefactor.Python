"""`riktig-py doctor`: whether the tool can refactor in a workspace (see the specification's library-cli-mcp-and-editor-interfaces.md, "Doctor")."""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from riktigrefactor import git_commit, newer_version, other_python
from riktigrefactor.newer_version import FetchDistTags
from riktigrefactor.protocol import RefusalError, RequestMistakeError
from riktigrefactor.python_version import RUNNING_VERSION, choose_version, name_of
from riktigrefactor.refactorings import REFACTORINGS
from riktigrefactor.report_issue import TOOL_NAME, operating_system, python_runtime
from riktigrefactor.version import VERSION
from riktigrefactor.workspace import Workspace

INSTALL_COMMAND = f"{TOOL_NAME} install"


def python_interpreter() -> str:
    return f"{python_runtime()} ({sys.executable})"


def _tool() -> dict[str, Any]:
    return {
        "name": TOOL_NAME,
        "version": VERSION,
        "operatingSystem": operating_system(),
        "runtime": python_runtime(),
    }


def _newer_version(
    environment: Mapping[str, str], fetch_dist_tags: FetchDistTags
) -> dict[str, Any]:
    reason = newer_version.reason_to_skip_the_check(VERSION, environment)
    if reason is not None:
        return {"status": "skipped", "reason": reason}
    try:
        dist_tags = fetch_dist_tags(environment)
    except (OSError, ValueError) as error:
        return {"status": "error", "message": f"{type(error).__name__}: {error}"}
    newer = newer_version.newer_version(VERSION, dist_tags)
    if newer is None:
        return {"status": "up-to-date"}
    return {"status": "newer", "version": newer.version, "tag": newer.tag}


def _workspace(workspace_argument: str | None, interpreter: str) -> dict[str, Any]:
    if workspace_argument is None:
        return {"status": "skipped", "reason": "no --workspace"}
    try:
        workspace = Workspace.load(workspace_argument)
    except RequestMistakeError as error:
        return {
            "status": "failed",
            "path": workspace_argument,
            "message": str(error),
        }
    except RefusalError as error:
        return {
            "status": "failed",
            "path": workspace_argument,
            "refusalCode": error.code,
            "message": error.message,
        }
    return {
        "status": "loaded",
        "path": workspace.root_text,
        "loadedWith": interpreter,
        "files": len(workspace.files),
    }


def _python(
    workspace_argument: str | None, option: str | None, known_source: str | None
) -> dict[str, Any]:
    """The version that a refactoring would be checked against."""
    if workspace_argument is None:
        return {"status": "skipped", "reason": "no --workspace"}
    if known_source is not None:
        version = name_of(RUNNING_VERSION)
        return {"status": "chosen", "version": version, "source": known_source}
    chosen: dict[str, Any] = {}
    try:
        choice = choose_version(workspace_argument, option)
        chosen = {"version": choice.name, "source": choice.source}
        if choice.version != RUNNING_VERSION:
            other_python.find_python(choice)
    except RequestMistakeError as error:
        return {"status": "failed", "message": str(error)}
    except RefusalError as error:
        return {
            "status": "refused",
            **chosen,
            "refusalCode": error.code,
            "message": error.message,
            "suggestion": error.suggestion,
        }
    return {"status": "chosen", **chosen}


def _refactorings() -> list[dict[str, Any]]:
    return [
        {"name": refactoring.name, "experimental": refactoring.is_experimental}
        for refactoring in REFACTORINGS
    ]


def _git(workspace_argument: str | None) -> dict[str, Any]:
    if workspace_argument is None:
        return {"status": "skipped", "reason": "no --workspace"}
    if shutil.which("git") is None:
        return {"status": "no-git", "gitOnPath": False, "inRepository": False}
    root = git_commit.git_repository_root(Path(workspace_argument))
    if root is None:
        return {"status": "no-repository", "gitOnPath": True, "inRepository": False}
    return {
        "status": "ok",
        "gitOnPath": True,
        "inRepository": True,
        "repositoryRoot": str(root),
    }


def _skill_file(claude_directory: Path) -> Path:
    return claude_directory / "skills" / TOOL_NAME / "SKILL.md"


def _skill(
    environment: Mapping[str, str], working_directory: Path, home_directory: Path
) -> dict[str, Any]:
    if environment.get("CLAUDECODE") != "1":
        return {"status": "skipped", "reason": "not running under Claude Code"}
    working_directory = working_directory.resolve()
    repository_root = git_commit.git_repository_root(working_directory)
    directories = [working_directory]
    if repository_root is not None:
        directories = [
            directory
            for directory in (working_directory, *working_directory.parents)
            if directory == repository_root or repository_root in directory.parents
        ]
    claude_directories = [directory / ".claude" for directory in directories]
    configured = environment.get("CLAUDE_CONFIG_DIR")
    claude_directories.append(
        Path(configured) if configured else home_directory / ".claude"
    )
    found = [
        str(_skill_file(directory))
        for directory in claude_directories
        if _skill_file(directory).is_file()
    ]
    if found:
        return {"status": "found", "found": found}
    return {"status": "not-found", "found": []}


def build_report(
    workspace_argument: str | None,
    environment: Mapping[str, str],
    working_directory: Path,
    home_directory: Path,
    fetch_dist_tags: FetchDistTags,
    interpreter: str,
    python_option: str | None = None,
    source_of_the_version: str | None = None,
) -> dict[str, Any]:
    return {
        "tool": _tool(),
        "newerVersion": _newer_version(environment, fetch_dist_tags),
        "workspace": _workspace(workspace_argument, interpreter),
        "python": _python(workspace_argument, python_option, source_of_the_version),
        "refactorings": _refactorings(),
        "git": _git(workspace_argument),
        "skill": _skill(environment, working_directory, home_directory),
    }


def exit_code_for(report: Mapping[str, Any]) -> int:
    """Only a workspace that does not load fails the check; the rest is for the reader to weigh."""
    return 1 if report["workspace"]["status"] == "failed" else 0


def _describe_newer_version(newer: Mapping[str, Any]) -> str:
    status = newer["status"]
    if status == "skipped":
        return f"not checked ({newer['reason']})"
    if status == "error":
        return f"could not check: {newer['message']}"
    if status == "up-to-date":
        return "none; this is the newest"
    return (
        f"{newer['version']} is available; this is {VERSION}. "
        f"Update with: npm install --global {TOOL_NAME}@{newer['tag']}"
    )


def _describe_workspace(workspace: Mapping[str, Any]) -> str:
    if workspace["status"] == "skipped":
        return f"not checked ({workspace['reason']})"
    if workspace["status"] == "failed":
        described = f"{workspace['path']} does not load: {workspace['message']}"
        if "refusalCode" in workspace:
            described += (
                f" A refactoring would be refused with [{workspace['refusalCode']}]."
            )
        return described
    return (
        f"{workspace['path']} loads with {workspace['loadedWith']}; "
        f"{workspace['files']} Python file(s)"
    )


def _describe_python(python: Mapping[str, Any]) -> list[str]:
    if python["status"] == "skipped":
        return [f"not checked ({python['reason']})"]
    if python["status"] == "failed":
        return [f"not known: {python['message']}"]
    if python["status"] == "chosen":
        return [f"{python['version']}, from {python['source']}"]
    return [
        f"a refactoring would be refused with [{python['refusalCode']}]: {python['message']}",
        *(f"  {line}" for line in python["suggestion"].split("\n")),
    ]


def _describe_git(git: Mapping[str, Any]) -> str:
    if git["status"] == "skipped":
        return f"not checked ({git['reason']})"
    if git["status"] == "no-git":
        return "git is not on the path, which --commit needs"
    if git["status"] == "no-repository":
        return "git is on the path, but the workspace is not in a git repository, which --commit needs"
    return f"git is on the path, and the workspace is in the repository at {git['repositoryRoot']}"


def _describe_skill(skill: Mapping[str, Any]) -> list[str]:
    if skill["status"] == "skipped":
        return [f"not checked ({skill['reason']})"]
    if skill["status"] == "found":
        return ["found:", *(f"  {path}" for path in skill["found"])]
    return [
        "not found in .claude/skills/ of the current directory up to the git root, or in the user's Claude Code directory.",
        "  Claude Code may still have the skill from a place doctor cannot see, such as a plugin.",
        f"  To install it, run: {INSTALL_COMMAND}",
    ]


def describe(report: Mapping[str, Any]) -> str:
    tool = report["tool"]
    lines = [
        f"Tool: {tool['name']} {tool['version']}",
        f"  {tool['operatingSystem']}",
        f"  {tool['runtime']}",
        f"Newer version: {_describe_newer_version(report['newerVersion'])}",
        f"Workspace: {_describe_workspace(report['workspace'])}",
    ]
    python_lines = _describe_python(report["python"])
    lines += [f"Python to check against: {python_lines[0]}", *python_lines[1:]]
    lines.append("Refactorings:")
    for refactoring in report["refactorings"]:
        mark = " [experimental]" if refactoring["experimental"] else ""
        lines.append(f"  {refactoring['name']}{mark}")
    lines.append(f"Git: {_describe_git(report['git'])}")
    skill_lines = _describe_skill(report["skill"])
    lines.append(f"Skill: {skill_lines[0]}")
    lines.extend(skill_lines[1:])
    return "\n".join(lines) + "\n"


def render(report: Mapping[str, Any], as_json: bool) -> str:
    if as_json:
        return json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    return describe(report)
