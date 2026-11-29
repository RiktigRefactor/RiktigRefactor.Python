"""Runs the katas under tests/katas: chains of refactorings, each applied to the output of the one before.

Each steps/<name>/actions.jsonl holds protocol requests, with locations in the output of the previous step.
A step with several requests is one batch. After every step, the output equals steps/<name>/expected/ and the program passes.
`RIKTIG_WRITE_EXPECTED=1` writes expected/ from the actual output; review it before keeping it.
"""

import json
from pathlib import Path

import pytest

from program_runner import run_program
from riktigrefactor import markers
from riktigrefactor.batch import BatchStatus, parse_actions, run_batch
from riktigrefactor.protocol import Position, Success
from riktigrefactor.workspace import Workspace
from test_cases import REFACTORINGS, WRITE_EXPECTED, read_tree, write_tree

KATAS_ROOT = Path(__file__).parent / "katas"


def apply_step(actions_text: str, workspace: Workspace) -> dict[str, str]:
    request_lines = actions_text.splitlines()
    if len(request_lines) > 1:
        batch_result = run_batch(parse_actions(actions_text, workspace), workspace)
        assert batch_result.status == BatchStatus.SUCCESS, batch_result
        return workspace.apply_edits(batch_result.edits)

    request_json = json.loads(request_lines[0])
    location = request_json["location"]
    selection = markers.Selection(Position(**location["start"]), Position(**location["end"]))
    refactoring = REFACTORINGS[request_json["refactoring"]]
    request = refactoring.make_request(location["file"], selection, request_json["options"])
    result = refactoring.run(request, workspace)
    assert isinstance(result, Success), result
    return workspace.apply_edits(result.edits)


@pytest.mark.parametrize("kata_directory", sorted(KATAS_ROOT.iterdir()), ids=lambda path: path.name)
def test_kata(kata_directory: Path, tmp_path: Path) -> None:
    files = read_tree(kata_directory / "input")
    program_directory = tmp_path / "program"
    write_tree(program_directory, files)
    input_outcome = run_program(program_directory)
    assert input_outcome.passed, f"the input program fails (a bad test):\n{input_outcome.output}"

    for step_directory in sorted((kata_directory / "steps").iterdir()):
        step = step_directory.name
        workspace = Workspace.from_texts(program_directory, files)
        changed_files = apply_step((step_directory / "actions.jsonl").read_text(encoding="utf-8"), workspace)
        files = {**files, **changed_files}
        if WRITE_EXPECTED:
            write_tree(step_directory / "expected", changed_files)
        assert changed_files == read_tree(step_directory / "expected"), f"{step}: the output differs from expected/"
        write_tree(program_directory, files)
        outcome = run_program(program_directory)
        assert outcome.passed, f"{step}: the refactored program fails (a correctness bug):\n{outcome.output}"
