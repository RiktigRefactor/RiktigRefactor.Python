"""`--commit`: stage and commit only the files a refactoring edited (the specification's commit-message-generation.md, "Committing")."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from riktigrefactor.protocol import Reason, RefusalCodes


class CommitFailedError(Exception):
    """git did not make the commit; the message holds git's output."""


def refusal_before_applying(
    workspace_root: Path, files_to_edit: Sequence[str]
) -> Reason | None:
    """Why the refactoring must not be applied and committed, or None. `files_to_edit` are relative to the workspace."""
    repository_root = git_repository_root(workspace_root)
    if repository_root is None:
        return Reason(
            RefusalCodes.NOT_A_GIT_REPOSITORY,
            f"{workspace_root} is not in a git repository, so --commit cannot commit.",
        )
    changed = _git(
        repository_root,
        "status",
        "--porcelain",
        "--untracked-files=all",
        "--",
        *_paths_in(repository_root, workspace_root, files_to_edit),
    ).stdout.strip()
    if changed:
        return Reason(
            RefusalCodes.UNCOMMITTED_CHANGES,
            f"A file that the refactoring would edit has uncommitted changes, so the commit would mix them in:\n{changed}",
            suggestion="Commit or stash those changes first.",
        )
    return None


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
        done = _git(repository_root, *command, standard_input=message)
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
    directory: Path, *arguments: str, standard_input: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *arguments],  # noqa: S607
        cwd=directory,
        input=standard_input,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env={**os.environ, "GIT_LITERAL_PATHSPECS": "1"},
    )
