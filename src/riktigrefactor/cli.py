"""The `riktig-py` command line (see docs/command-line.md)."""

import argparse
import json
import sys
from collections.abc import Sequence
from importlib import resources
from pathlib import Path

from riktigrefactor import markers
from riktigrefactor.batch import BatchRequestError, BatchResult, BatchStatus, parse_actions, run_batch
from riktigrefactor.diff import unified_diff
from riktigrefactor.protocol import Location, RefusalError, Refused, Result, Success, to_json
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    UsageError,
    parse_position,
    parse_range,
)
from riktigrefactor.refactorings import REFACTORINGS, REFACTORINGS_BY_NAME
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace

EXIT_SUCCESS = 0
EXIT_REFUSED = 1
EXIT_ERROR = 2


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="riktig-py",
        description="Seriously safe refactorings for Python.",
        epilog="AI agents: run `riktig-py skill` before using this tool.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def add_common_arguments(command: argparse.ArgumentParser) -> None:
        command.add_argument("--workspace", default=".", help="the project root directory (default: the current directory)")
        command.add_argument("--file", help="the file to refactor; optional when exactly one file has selection markers")
        command.add_argument("--apply", action="store_true", help="write the changes to disk instead of printing a diff")
        command.add_argument("--json", action="store_true", help="print the protocol result as JSON instead of a diff")
        command.add_argument(
            "--selection-pattern",
            help="a regular expression for the code you mean to change; refuse if the location holds something else."
            " Without --at, --range, or markers, its one group gives the location",
        )

    for refactoring in REFACTORINGS:
        command = commands.add_parser(refactoring.name, help=refactoring.help)
        add_common_arguments(command)
        if isinstance(refactoring.location_kind, OverRange):
            command.add_argument(
                "--range",
                help=f"{refactoring.location_kind.what_the_range_holds}, LINE:COLUMN-LINE:COLUMN;"
                " omit it to use markers in the file or --selection-pattern",
            )
        else:
            command.add_argument(
                "--at", help="the cursor, LINE:COLUMN; omit it to use a marker in the file or --selection-pattern"
            )
        refactoring.add_command_line_options(command)

    batch_command = commands.add_parser("batch", help="run several refactorings together, from a JSON Lines file")
    batch_command.add_argument("--workspace", default=".", help="the project root directory (default: the current directory)")
    batch_command.add_argument("actions", help="the JSON Lines file of requests, with locations in the original files")
    mode = batch_command.add_mutually_exclusive_group()
    mode.add_argument("--atomic", action="store_true", help="apply nothing if any action is refused (the default)")
    mode.add_argument("--best-effort", action="store_true", help="apply the actions that succeed without conflict")
    batch_command.add_argument("--apply", action="store_true", help="write the changes to disk instead of printing a diff")
    batch_command.add_argument("--json", action="store_true", help="print the batch result as JSON instead of a diff")
    commands.add_parser("skill", help="print the instructions for AI agents (SKILL.md)")
    return parser


def _marked_selections(workspace: Workspace, file: str | None) -> list[tuple[str, str, markers.Selection]]:
    """The path, the text without markers, and the selection of each file that has markers."""
    candidates = [workspace.file(file).path] if file else list(workspace.files)
    found = []
    for path in candidates:
        stripped, selection = markers.strip_markers(workspace.files[path].text)
        if selection is not None:
            found.append((path, stripped, selection))
    return found


def _run(arguments: argparse.Namespace) -> tuple[Workspace, Workspace, Result]:
    refactoring = REFACTORINGS_BY_NAME[arguments.command]
    original = Workspace.load(arguments.workspace)
    workspace = original
    if isinstance(refactoring.location_kind, OverRange):
        explicit_range = parse_range(arguments.range) if arguments.range else None
        selection_start, selection_end = explicit_range if explicit_range else (None, None)
    else:
        explicit = parse_position(arguments.at) if arguments.at else None
        selection_start = selection_end = explicit
    if selection_start is None or selection_end is None:
        marked = _marked_selections(original, arguments.file)
        if not marked and arguments.selection_pattern is not None:
            return _run_at_pattern(refactoring, original, arguments)
        if len(marked) != 1:
            raise UsageError(
                "Give --at or --range, mark the selection in exactly one file, or give --file and --selection-pattern."
            )
        file, stripped, selection = marked[0]
        workspace = original.with_texts({file: stripped})
        selection_start, selection_end = selection.start, selection.end
    else:
        if not arguments.file:
            raise UsageError("--file is required with --at or --range.")
        file = original.file(arguments.file).path
    location = Location(file, selection_start, selection_end, arguments.selection_pattern)
    result = refactoring.run(refactoring.request_from_arguments(location, arguments), workspace)
    return original, workspace, result


def _run_at_pattern(
    refactoring: RefactoringDescriptor, workspace: Workspace, arguments: argparse.Namespace
) -> tuple[Workspace, Workspace, Result]:
    if not arguments.file:
        raise UsageError("--file is required to find the location from --selection-pattern.")
    file = workspace.file(arguments.file).path
    is_range = isinstance(refactoring.location_kind, OverRange)
    try:
        location = locate_by_pattern(file, arguments.selection_pattern, is_range, workspace)
    except RefusalError as refusal:
        return workspace, workspace, Refused(workspace.root_text, (refusal.to_reason(),))
    return workspace, workspace, refactoring.run(refactoring.request_from_arguments(location, arguments), workspace)


def _describe_refusal(result: Result) -> str:
    lines = []
    for reason in result.reasons:  # type: ignore[union-attr]
        where = ""
        if reason.location is not None:
            where = f" ({reason.location.file}:{reason.location.start.line}:{reason.location.start.column})"
        lines.append(f"refused [{reason.code}]{where}: {reason.message}")
        if reason.suggestion:
            lines.append(f"  suggestion: {reason.suggestion}")
    return "\n".join(lines)


def _describe_batch_refusals(result: BatchResult) -> str:
    lines = []
    for action in result.actions:
        if isinstance(action.result, Success):
            continue
        conflicts = ""
        if action.conflicts_with:
            conflicts = f" (conflicts with line {', '.join(str(line) for line in action.conflicts_with)})"
        for description in _describe_refusal(action.result).split("\n"):
            lines.append(f"line {action.line}{conflicts}: {description}")
    return "\n".join(lines)


def _main_batch(arguments: argparse.Namespace) -> int:
    try:
        workspace = Workspace.load(arguments.workspace)
        actions_text = Path(arguments.actions).read_text(encoding="utf-8")
        actions = parse_actions(actions_text, workspace)
        result = run_batch(actions, workspace, best_effort=arguments.best_effort)
    except (OSError, BatchRequestError, RefusalError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR
    if arguments.json:
        print(json.dumps(result.to_json(), indent=2, ensure_ascii=False))
    else:
        refusals = _describe_batch_refusals(result)
        if refusals:
            print(refusals, file=sys.stderr)
    new_texts = workspace.apply_edits(result.edits)
    if arguments.apply:
        workspace.write_texts(new_texts)
        if not arguments.json and new_texts:
            print(f"applied changes to {len(new_texts)} file(s)")
    elif not arguments.json:
        original_texts = {path: workspace.files[path].text for path in new_texts if path in workspace.files}
        sys.stdout.write(unified_diff(original_texts, new_texts))
        for warning in result.warnings:
            print(f"warning [{warning.code}]: {warning.message}", file=sys.stderr)
    if result.status == BatchStatus.SUCCESS:
        return EXIT_SUCCESS
    return EXIT_REFUSED


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_argument_parser().parse_args(argv)
    if arguments.command == "batch":
        return _main_batch(arguments)
    if arguments.command == "skill":
        sys.stdout.write(resources.files("riktigrefactor").joinpath("SKILL.md").read_text(encoding="utf-8"))
        return EXIT_SUCCESS
    try:
        original, workspace, result = _run(arguments)
    except (UsageError, RefusalError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR
    except markers.MarkerError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR
    if arguments.json:
        print(json.dumps(to_json(result), indent=2, ensure_ascii=False))
    if not isinstance(result, Success):
        if not arguments.json:
            print(_describe_refusal(result), file=sys.stderr)
        return EXIT_REFUSED
    new_texts = {path: file.text for path, file in workspace.files.items() if file.text != original.files[path].text}
    new_texts.update(workspace.apply_edits(result.edits))
    original_texts = {path: original.files[path].text for path in new_texts if path in original.files}
    if arguments.apply:
        workspace.write_texts(new_texts)
        if not arguments.json:
            print(f"applied changes to {len(new_texts)} file(s)")
    elif not arguments.json:
        sys.stdout.write(unified_diff(original_texts, new_texts))
        for warning in result.warnings:
            print(f"warning [{warning.code}]: {warning.message}", file=sys.stderr)
    return EXIT_SUCCESS


if __name__ == "__main__":
    sys.exit(main())
