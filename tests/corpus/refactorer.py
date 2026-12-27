"""Uses the refactorings on one workspace as the command line does, without reading the workspace again each time."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from riktigrefactor import cli
from riktigrefactor.batch import (
    BatchRequestError,
    BatchStatus,
    parse_actions,
    run_actions_together,
)
from riktigrefactor.protocol import Location, RefusalError, Refused, RequestMistakeError
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    UsageError,
    parse_position,
    parse_range,
)
from riktigrefactor.refactorings import REFACTORINGS_BY_NAME
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace

if TYPE_CHECKING:
    from corpus_format import Attack

_PARSER = cli.build_argument_parser()


class Refactorer:
    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._refused_to_load: str | None = None
        try:
            self._workspace = Workspace.load(directory)
        except RefusalError as refusal:
            self._refused_to_load = refusal.code

    def refactor(self, attack: Attack) -> tuple[str, dict[str, bytes] | None]:
        """The verdict, and when it is accepted, the new content of each file that changes."""
        if self._refused_to_load is not None:
            return self._refused_to_load, None
        answers: list[tuple[str, dict[str, bytes] | None]] = []

        def answer() -> int:
            try:
                answers.append(self._answer(attack))
            except RefusalError as refusal:
                answers.append((refusal.code, None))
            except (UsageError, RequestMistakeError, BatchRequestError) as mistake:
                answers.append(
                    (f"mistake in the request ({type(mistake).__name__})", None)
                )
            except Exception as error:
                answers.append((f"crashed: {type(error).__name__}", None))
            return 0

        cli._with_a_deep_stack(answer)
        return answers[0]

    def _answer(self, attack: Attack) -> tuple[str, dict[str, bytes] | None]:
        workspace = self._workspace
        if attack.arguments[0] == "batch":
            actions = parse_actions("\n".join(attack.batched_requests), workspace)
            batch = run_actions_together(
                actions,
                workspace,
                best_effort="--best-effort" in attack.arguments,
                allow_experimental=True,
            )
            if batch.status == BatchStatus.REFUSED:
                results = [action.result for action in batch.actions]
                refused = [r for r in results if isinstance(r, Refused)]
                return _codes(refused), None
            return "accepted", self._changed(workspace.apply_edits(batch.edits))
        result = self._run(attack.arguments)
        if isinstance(result, Refused):
            return _codes([result]), None
        return "accepted", self._changed(workspace.apply_edits(result.edits))

    def _run(self, given: Sequence[str]):
        command, *options = given
        if "--file" not in options:
            options = ["--file", "main.py", *options]
        everything = [command, "--workspace", str(self._directory), *options]
        arguments = _PARSER.parse_args(everything)
        arguments.experimental = True
        arguments.labeled_locations = {}
        refactoring = REFACTORINGS_BY_NAME[command]
        is_range = isinstance(refactoring.location_kind, OverRange)
        file = self._workspace.file(arguments.file).path
        pattern = arguments.selection_pattern
        if is_range and arguments.range:
            location = Location(file, *parse_range(arguments.range), pattern)
        elif not is_range and arguments.at:
            position = parse_position(arguments.at)
            location = Location(file, position, position, pattern)
        else:
            location = locate_by_pattern(file, pattern, is_range, self._workspace)
        request = refactoring.request_from_arguments(location, arguments)
        return refactoring.run(request, self._workspace)

    def _changed(self, texts: dict[str, str]) -> dict[str, bytes]:
        return {
            name: self._workspace._encoded(name, text) for name, text in texts.items()
        }


def _codes(refused: Sequence[Refused]) -> str:
    codes = {reason.code for result in refused for reason in result.reasons}
    return " ".join(sorted(codes))
