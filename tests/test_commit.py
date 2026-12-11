"""`--commit-message` and `--commit` (the specification's commits.md)."""

import json
import subprocess
from importlib import metadata
from pathlib import Path

import pytest
import test_cases
from inline_approval import verify_inline

from riktigrefactor import cli
from riktigrefactor.commit_message import commit_message
from riktigrefactor.protocol import Success
from riktigrefactor.refactorings import REFACTORINGS
from riktigrefactor.workspace import Workspace

ORDER = (
    "class Order:\n"
    "    def total(self):\n"
    "        count = 1  # |count\n"
    "        return count\n"
    "\n"
    "\n"
    "assert Order().total() == 1\n"
)


def git(repository: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments],  # noqa: S607
        cwd=repository,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


@pytest.fixture
def repository(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "config", "user.email", "test@example.com")
    (tmp_path / "order.py").write_text(ORDER, encoding="utf-8", newline="")
    (tmp_path / "other.py").write_text("other = 1\n", encoding="utf-8", newline="")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "first")
    return tmp_path


def rename_count_to_n(repository: Path, *flags: str) -> int:
    return cli.main(
        ["rename", "--workspace", str(repository), "--new-name", "n", *flags]
    )


def last_commit_message(repository: Path) -> str:
    return git(repository, "log", "-1", "--format=%B").rstrip("\n")


def committed_files(repository: Path) -> str:
    return git(repository, "show", "--name-only", "--format=", "HEAD").strip()


def test_commit_message_is_printed_after_the_diff(repository, capsys):
    """
    . r rename `Order.total.count` -> `Order.total.n`

    Behavior-preserving rename across 1 file(s) (2 edit(s)).

    Refactor: rename python order.py:3:9 {"newName":"n"}
    Refactor-Tool: riktig-py VERSION
    """
    rename_count_to_n(repository, "--commit-message")
    printed = capsys.readouterr().out
    verify_inline(
        printed[printed.index(". r ") :].replace(
            metadata.version("riktigrefactor"), "VERSION"
        )
    )


def test_the_json_result_has_the_commit_object(repository, capsys):
    rename_count_to_n(repository, "--commit-message", "--json")
    commit = json.loads(capsys.readouterr().out)["commit"]
    assert sorted(commit) == ["body", "subject", "trailer"]
    assert commit["subject"] == ". r rename `Order.total.count` -> `Order.total.n`"


def first_successful_case(refactoring_name: str) -> Path:
    directory = test_cases.CASES_ROOT / refactoring_name
    return next(
        case.parent
        for case in sorted(directory.glob("*/*/case.json"))
        if "refuse" not in json.loads(case.read_text(encoding="utf-8"))
    )


def subject_of_first_case(refactoring_name: str, tmp_path: Path) -> str:
    case = first_successful_case(refactoring_name)
    files, selection_file, selection = test_cases.strip_markers_from_files(
        test_cases.read_tree(case / "input")
    )
    test_cases.write_tree(tmp_path, files)
    workspace = Workspace.load(tmp_path)
    metadata = json.loads((case / "case.json").read_text(encoding="utf-8"))
    refactoring = test_cases.REFACTORINGS[refactoring_name]
    request = refactoring.make_request(
        selection_file, selection, metadata.get("options", {})
    )
    result = refactoring.run(request, workspace)
    assert isinstance(result, Success)
    return commit_message(refactoring_name, request, workspace, result).subject


def test_every_refactoring_has_a_subject(tmp_path):
    """
    . r rename `Game.p1points` -> `Game.player1_points`
    . r move `run._double` to module level
    . r inline variable `compute.base`
    . r make instance `total` on `order`
    . r remove dead assignment `score.points`
    . r return from each branch in `endgame_score`
    . r replace parameter `factor` of `scaled` with value
    . r unroll loop in `first_multiples`
    . r remove unused import `dumps`
    . r introduce guard clause in `half`
    . r replace `size` with `area`
    . r move `total` to module `pricing`
    . r extract object `QuoteLine` from arguments of `quote`
    . r inline function `pair`
    . r extract iife in `fetch_total`
    . r extract generator in `numbers`
    . r extract constant `TIE_NAMES`
    . r extract variable `count` in `describe`
    . r make static `Order.total`
    . r move `Order.LIMIT` -> `pricing.Pricing.LIMIT`
    """
    subjects = [
        subject_of_first_case(refactoring.name, tmp_path / refactoring.name)
        for refactoring in REFACTORINGS
    ]
    verify_inline("\n".join(subjects))
