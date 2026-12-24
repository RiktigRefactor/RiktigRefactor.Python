"""`--commit`: stage and commit only the files a refactoring edited (the specification's commit-message-generation.md, "Committing")."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from riktigrefactor import source_files
from riktigrefactor.protocol import Reason, RefusalCodes
from riktigrefactor.workspace import Workspace


class CommitFailedError(Exception):
    """git did not make the commit; the message holds git's output."""


def refusal_before_applying(
    workspace: Workspace, files_to_edit: Sequence[str]
) -> Reason | None:
    """Why the refactoring must not be applied and committed, or None. `files_to_edit` are relative to the workspace."""
    repository_root = git_repository_root(workspace.root)
    if repository_root is None:
        return Reason(
            RefusalCodes.NOT_A_GIT_REPOSITORY,
            f"{workspace.root} is not in a git repository, so --commit cannot commit.",
        )
    changed = _status(
        repository_root,
        "--ignored",
        "--",
        *_paths_in(repository_root, workspace.root, files_to_edit),
    )
    if changed:
        return _uncommitted_changes(
            "A file that the refactoring would edit has uncommitted changes, so the commit would mix them in",
            changed,
        )
    changed = [
        (state, path)
        for state, path in _status(
            repository_root, "--", *_paths_in(repository_root, workspace.root, ["."])
        )
        if _is_read_by_the_tool(workspace, repository_root, state, path)
    ]
    if changed:
        return _uncommitted_changes(
            "Another file that the workspace is built from has uncommitted changes, which the check of the refactoring "
            "relied on and the commit would not have",
            changed,
        )
    return None


def _uncommitted_changes(what: str, changed: list[tuple[str, str]]) -> Reason:
    files = "\n".join(f"{state} {path}" for state, path in changed)
    return Reason(
        RefusalCodes.UNCOMMITTED_CHANGES,
        f"{what}:\n{files}",
        suggestion="Commit or stash those changes first.",
    )


def _status(repository_root: Path, *arguments: str) -> list[tuple[str, str]]:
    """The two letters of `git status --porcelain` and the path, relative to the repository, of each changed file."""
    done = _git(
        repository_root,
        "status",
        "--porcelain",
        "-z",
        "--no-renames",
        "--untracked-files=all",
        "--ignore-submodules=none",
        *arguments,
    )
    if done.returncode != 0:
        # Without the status, nothing shows that the files are committed.
        return [("??", f"(git status failed: {done.stderr.strip()})")]
    return [(entry[:2], entry[3:]) for entry in done.stdout.split("\0") if entry]


def _is_read_by_the_tool(
    workspace: Workspace, repository_root: Path, state: str, path: str
) -> bool:
    """Whether the version on disk, or the last committed one, is a file that the workspace is built from."""
    on_disk = repository_root / path
    try:
        relative = on_disk.relative_to(workspace.root).as_posix()
    except ValueError:
        return True  # the workspace is in a submodule, or git gave no path
    if on_disk.is_dir():  # a submodule, or another repository
        return any(file.startswith(f"{relative}/") for file in workspace.files)
    if relative in workspace.files:
        return True
    if on_disk.is_file() and source_files.is_read_besides_python_files(
        relative, on_disk.read_bytes()
    ):
        return True
    if state == "??":
        return False
    committed = _committed_content(repository_root, path)
    return committed is not None and (
        source_files.is_python_file_that_may_be_source(relative)
        or source_files.is_read_besides_python_files(relative, committed)
    )


def _committed_content(repository_root: Path, path: str) -> bytes | None:
    done = subprocess.run(
        ["git", "cat-file", "blob", f"HEAD:{path}"],  # noqa: S607
        cwd=repository_root,
        capture_output=True,
        check=False,
    )
    return done.stdout if done.returncode == 0 else None


def commit_files(
    workspace_root: Path, edited_files: Sequence[str], message: str
) -> None:
    """Raises `CommitFailedError`. Never amends, pushes, or skips hooks."""
    repository_root = git_repository_root(workspace_root)
    assert repository_root is not None
    paths = _paths_in(repository_root, workspace_root, edited_files)
    for command in (
        ("add", "--", *paths),
        ("commit", "--file=-", "--", *paths),
    ):
        # A hook may print anything, and it must not turn a failed commit into another error.
        done = _git(
            repository_root,
            *command,
            standard_input=message,
            undecodable_output="replace",
        )
        if done.returncode != 0:
            raise CommitFailedError(f"{done.stdout}{done.stderr}".strip())


def git_repository_root(workspace_root: Path) -> Path | None:
    try:
        done = _git(workspace_root, "rev-parse", "--show-toplevel")
    except (FileNotFoundError, NotADirectoryError):
        return None
    if done.returncode != 0:
        return None
    return Path(done.stdout.strip()).resolve()


def _paths_in(
    repository_root: Path, workspace_root: Path, files: Sequence[str]
) -> list[str]:
    return [
        (workspace_root.resolve() / file).relative_to(repository_root).as_posix()
        for file in files
    ]


def _git(
    directory: Path,
    *arguments: str,
    standard_input: str | None = None,
    undecodable_output: str = "strict",
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *arguments],  # noqa: S607
        cwd=directory,
        input=standard_input,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors=undecodable_output,
        check=False,
        env={**os.environ, "GIT_LITERAL_PATHSPECS": "1"},
    )
