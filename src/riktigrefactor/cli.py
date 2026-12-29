"""The `riktig-py` command line (see docs/command-line.md)."""

from __future__ import annotations

import argparse
import errno
import json
import os
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from riktigrefactor import (
    batch_switch,
    doctor,
    git_commit,
    markers,
    newer_version,
    other_python,
    report_issue,
)
from riktigrefactor.batch import (
    BatchRequestError,
    BatchResult,
    BatchStatus,
    parse_actions,
    python_of_actions,
    run_batch,
)
from riktigrefactor.commit_message import commit_message
from riktigrefactor.diff import unified_diff
from riktigrefactor.explanations import UnknownCodeError, explain, text_of_explanation
from riktigrefactor.install_instructions import install_instructions_from
from riktigrefactor.mcp_server import serve_standard_streams
from riktigrefactor.mcp_tools import call_tool
from riktigrefactor.protocol import (
    ALLOW_CALLER_INFO_CHANGES_OPTION,
    PYTHON_OPTION,
    Location,
    Reason,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Refused,
    RequestMistakeError,
    Result,
    Success,
    to_json,
)
from riktigrefactor.python_version import RUNNING_VERSION, choose_version
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    UsageError,
    parse_position,
    parse_range,
)
from riktigrefactor.refactorings import REFACTORINGS, REFACTORINGS_BY_NAME
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.version import VERSION
from riktigrefactor.workspace import Workspace

EXIT_SUCCESS = 0
EXIT_REFUSED = 1
EXIT_ERROR = 2
EXIT_COMMIT_FAILED = 3
"""`--commit` applied the changes, but git made no commit."""

_STACK_SIZE = 128 * 1024 * 1024
_RECURSION_LIMIT = 100_000


def _add_experimental_argument(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--experimental",
        action="store_true",
        help="allow refactorings marked [experimental] in --help",
    )


def _add_python_argument(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--python",
        metavar="VERSION",
        help="the version of Python to check against, such as 3.9; needed unless the project names exactly one"
        " version, or has a setting: python in [tool.riktig] of pyproject.toml, or in riktig.toml",
    )


def _add_batch_command(
    commands: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    batch_command = commands.add_parser(
        "batch", help="run several refactorings together, from a JSON Lines file"
    )
    batch_command.add_argument(
        "--workspace",
        default=".",
        help="the project root directory (default: the current directory)",
    )
    batch_command.add_argument(
        "actions",
        help="the JSON Lines file of requests, with locations in the original files",
    )
    _add_python_argument(batch_command)
    mode = batch_command.add_mutually_exclusive_group()
    mode.add_argument(
        "--atomic",
        action="store_true",
        help="apply nothing if any action is refused (the default)",
    )
    mode.add_argument(
        "--best-effort",
        action="store_true",
        help="apply the actions that succeed without conflict",
    )
    batch_command.add_argument(
        "--apply",
        action="store_true",
        help="write the changes to disk instead of printing a diff",
    )
    batch_command.add_argument(
        "--json",
        action="store_true",
        help="print the batch result as JSON instead of a diff",
    )
    batch_command.add_argument(
        "--commit-message",
        action="store_true",
        help="print the generated commit message (it is in the JSON result as `commit`)",
    )
    batch_command.add_argument(
        "--commit",
        action="store_true",
        help="not supported: batch results cannot be committed yet",
    )
    _add_experimental_argument(batch_command)


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="riktig-py",
        description="Seriously safe refactorings for Python.",
        epilog="AI agents: run `riktig-py skill` before using this tool.",
    )
    commands = parser.add_subparsers(dest="command")
    commands.required = True

    def add_common_arguments(command: argparse.ArgumentParser) -> None:
        command.add_argument(
            "--workspace",
            default=".",
            help="the project root directory (default: the current directory)",
        )
        command.add_argument(
            "--file",
            help="the file to refactor; optional when exactly one file has selection markers",
        )
        _add_python_argument(command)
        command.add_argument(
            "--apply",
            action="store_true",
            help="write the changes to disk instead of printing a diff",
        )
        command.add_argument(
            "--json",
            action="store_true",
            help="print the protocol result as JSON instead of a diff",
        )
        command.add_argument(
            "--selection-pattern",
            help="a regular expression for the code you mean to change; refuse if the location holds something else."
            " Without --at, --range, or markers, its one group gives the location",
        )
        command.add_argument(
            "--commit-message",
            action="store_true",
            help="print the generated commit message (it is in the JSON result as `commit`)",
        )
        command.add_argument(
            "--commit",
            action="store_true",
            help="apply the changes, then commit only the edited files with the generated commit message",
        )
        _add_experimental_argument(command)

    for refactoring in REFACTORINGS:
        mark = " [experimental]" if refactoring.is_experimental else ""
        command = commands.add_parser(refactoring.name, help=refactoring.help + mark)
        add_common_arguments(command)
        if isinstance(refactoring.location_kind, OverRange):
            command.add_argument(
                "--range",
                help=f"{refactoring.location_kind.what_the_range_holds}, LINE:COLUMN-LINE:COLUMN;"
                " omit it to use markers in the file or --selection-pattern",
            )
        else:
            command.add_argument(
                "--at",
                help="the cursor, LINE:COLUMN; omit it to use a marker in the file or --selection-pattern",
            )
        refactoring.add_command_line_options(command)
        if refactoring.name != "rename":
            command.add_argument(
                "--allow-caller-info-changes",
                action="store_true",
                help="accepted as in the tools for other languages; Python has no caller information, so it changes nothing",
            )

    if batch_switch.BATCH_IS_ON:
        _add_batch_command(commands)
    explain_command = commands.add_parser(
        "explain-refusal",
        help="say what a refusal or warning code means, and what to do next",
    )
    explain_command.add_argument("code", help="such as binding-would-change")
    explain_command.add_argument(
        "--json", action="store_true", help="print the explanation as JSON"
    )
    commands.add_parser(
        "mcp", help="run an MCP server for AI agents on stdin and stdout"
    )
    commands.add_parser("skill", help="print the instructions for AI agents (SKILL.md)")
    commands.add_parser(
        "install",
        help="print instructions for an AI agent to install a riktig-py skill; installs nothing itself",
    )
    commands.add_parser(
        "report-issue",
        help="print a draft issue for a problem with riktig-py; it sends nothing",
    )
    doctor_command = commands.add_parser(
        "doctor",
        help="report whether riktig-py can refactor in a workspace; it changes nothing",
    )
    doctor_command.add_argument(
        "--workspace",
        help="the project root directory to check; without it, the workspace and git checks are skipped",
    )
    _add_python_argument(doctor_command)
    doctor_command.add_argument(
        "--json",
        action="store_true",
        help="print the report as JSON",
    )
    return parser


_NO_SINGLE_LOCATION = (
    "Give --at or --range, mark the selection in exactly one file,"
    " or give --file and --selection-pattern."
)


def _marked_files(
    workspace: Workspace, file: str | None
) -> dict[str, markers.MarkedText]:
    """The files that have markers, by path."""
    candidates = [workspace.file(file).path] if file else list(workspace.files)
    marked = {
        path: markers.strip_all_markers(workspace.files[path].text)
        for path in candidates
    }
    return {
        path: text for path, text in marked.items() if text.selection or text.labeled
    }


def _labeled_locations(
    marked: dict[str, markers.MarkedText],
) -> dict[str, list[Location]]:
    found: dict[str, list[Location]] = {}
    for path, text in marked.items():
        for label, selections in text.labeled.items():
            found.setdefault(label, []).extend(
                Location(path, selection.start, selection.end)
                for selection in selections
            )
    return found


def _run(arguments: argparse.Namespace) -> tuple[Workspace, Workspace, Result]:
    refactoring = REFACTORINGS_BY_NAME[arguments.command]
    original = Workspace.load(arguments.workspace)
    workspace = original
    if isinstance(refactoring.location_kind, OverRange):
        explicit_range = parse_range(arguments.range) if arguments.range else None
        selection_start, selection_end = explicit_range or (None, None)
    else:
        explicit = parse_position(arguments.at) if arguments.at else None
        selection_start = selection_end = explicit
    has_selection = selection_start is not None and selection_end is not None
    marked = {} if has_selection else _marked_files(original, arguments.file)
    selected = [path for path, text in marked.items() if text.selection]
    arguments.labeled_locations = _labeled_locations(marked) if selected else {}
    if has_selection:
        if not arguments.file:
            raise UsageError("--file is required with --at or --range.")
        file = original.file(arguments.file).path
        location = Location(
            file, selection_start, selection_end, arguments.selection_pattern
        )
    elif selected:
        if len(selected) != 1:
            raise UsageError(_NO_SINGLE_LOCATION)
        [file] = selected
        selection = marked[file].selection
        workspace = original.with_texts(
            {path: text.text for path, text in marked.items()}
        )
        location = Location(
            file, selection.start, selection.end, arguments.selection_pattern
        )
    elif arguments.selection_pattern is not None:
        if not arguments.file:
            raise UsageError(
                "--file is required to find the location from --selection-pattern."
            )
        file = original.file(arguments.file).path
        is_range = isinstance(refactoring.location_kind, OverRange)
        try:
            location = locate_by_pattern(
                file, arguments.selection_pattern, is_range, original
            )
        except RefusalError as refusal:
            return (
                original,
                original,
                Refused(original.root_text, (refusal.to_reason(),)),
            )
    else:
        raise UsageError(_NO_SINGLE_LOCATION)
    request = refactoring.request_from_arguments(location, arguments)
    result = refactoring.run(request, workspace)
    if isinstance(result, Success) and (arguments.commit_message or arguments.commit):
        given_options = request.to_json("")["options"]
        if getattr(arguments, "allow_caller_info_changes", False):
            given_options[ALLOW_CALLER_INFO_CHANGES_OPTION] = True
        if arguments.python is not None:
            given_options[PYTHON_OPTION] = arguments.python
        message = commit_message(
            refactoring.name, request, workspace, result, given_options
        )
        result = replace(result, commit=message)
    return original, workspace, result


def _describe_place(location: Location | None) -> str:
    if location is None:
        return ""
    return f" ({location.file}:{location.start.line}:{location.start.column})"


def _print_warnings(result: Success | BatchResult) -> None:
    for warning in result.warnings:
        print(
            f"warning [{warning.code}]{_describe_place(warning.location)}: {warning.message}",
            file=sys.stderr,
        )


def _describe_refusal(result: Result) -> str:
    lines = []
    for reason in result.reasons:
        lines.append(
            f"refused [{reason.code}]{_describe_place(reason.location)}: {reason.message}"
        )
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
    if arguments.commit:
        refusal = Refused(
            str(Path(arguments.workspace).resolve()),
            (
                Reason(
                    RefusalCodes.COMMIT_UNSUPPORTED_FOR_BATCH,
                    "--commit is not supported with batch.",
                    suggestion="Apply the batch, then commit the changes yourself.",
                ),
            ),
        )
        if arguments.json:
            print(json.dumps(to_json(refusal), indent=2, ensure_ascii=False))
        else:
            print(_describe_refusal(refusal), file=sys.stderr)
        return EXIT_REFUSED
    exit_code = _run_with_other_python(arguments)
    if exit_code is not None:
        return exit_code
    try:
        workspace = Workspace.load(arguments.workspace)
        actions_text = Path(arguments.actions).read_text(encoding="utf-8")
        actions = parse_actions(actions_text, workspace)
        result = run_batch(
            actions,
            workspace,
            best_effort=arguments.best_effort,
            allow_experimental=arguments.experimental,
        )
        if not arguments.commit_message:
            result = replace(result, commit=None)
    except RefusalError as error:
        _report_error_with_a_code(error, arguments)
        return EXIT_ERROR
    except (OSError, BatchRequestError, RequestMistakeError) as error:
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
        if not _write(workspace, new_texts):
            return EXIT_ERROR
        if not arguments.json and new_texts:
            print(f"applied changes to {len(new_texts)} file(s)")
    elif not arguments.json:
        original_texts = {
            path: workspace.files[path].text
            for path in new_texts
            if path in workspace.files
        }
        sys.stdout.write(unified_diff(original_texts, new_texts))
        _print_warnings(result)
    if not arguments.json and result.commit is not None:
        print(result.commit.text, end="")
    if result.status == BatchStatus.SUCCESS:
        return EXIT_SUCCESS
    return EXIT_REFUSED


def _write(workspace: Workspace, new_texts: Mapping[str, str]) -> bool:
    try:
        workspace.write_texts(new_texts)
    except OSError as error:
        notes = getattr(error, "__notes__", None)
        outcome = " ".join(notes) if notes else "No file was changed."
        print(f"error: cannot apply the changes: {error}. {outcome}", file=sys.stderr)
        return False
    return True


def main(argv: Sequence[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else list(argv)
    if given[:1] == ["batch"] and not batch_switch.BATCH_IS_ON:
        print(f"error: {batch_switch.BATCH_IS_OFF_MESSAGE}", file=sys.stderr)
        return EXIT_ERROR
    arguments = build_argument_parser().parse_args(given)
    arguments.given = given
    arguments.is_the_chosen_python = False
    return _with_a_deep_stack(lambda: _main_reporting_failures(arguments))


def run_with_this_python(given: Sequence[str]) -> int:
    """For other_python.py: runs the command as `main` does, with this Python as the version that was chosen. The first
    argument says what chose it, since this Python may read less of a project's files.
    """
    arguments = build_argument_parser().parse_args(given[1:])
    arguments.is_the_chosen_python = True
    arguments.source_of_the_version = given[0]
    return _with_a_deep_stack(lambda: _main_reporting_failures(arguments))


def answer_one_mcp_call(_: Sequence[str]) -> int:
    """For other_python.py: reads a call of an MCP tool from stdin, and prints its result."""
    call = json.loads(sys.stdin.read())

    def answer() -> int:
        result = call_tool(call["name"], call["arguments"], is_the_chosen_python=True)
        print(json.dumps(result))
        return EXIT_SUCCESS

    return _with_a_deep_stack(answer)


def _other_python_for(arguments: argparse.Namespace) -> other_python.OtherPython | None:
    """The Python that must run the command, or None for the running one; raises `RefusalError`."""
    if arguments.is_the_chosen_python:
        return None
    option = arguments.python
    if option is None and arguments.command == "batch":
        option = python_of_actions(Path(arguments.actions).read_text(encoding="utf-8"))
    chosen = choose_version(arguments.workspace, option)
    if chosen.version == RUNNING_VERSION:
        return None
    return other_python.find_python(chosen)


def _run_with_other_python(arguments: argparse.Namespace) -> int | None:
    """The exit code of the command, run by the Python that it needs; None when that is the running one."""
    try:
        other = _other_python_for(arguments)
    except RefusalError as refusal:
        root = str(Path(arguments.workspace).resolve())
        _report_refusal(Refused(root, (refusal.to_reason(),)), arguments.json)
        return EXIT_REFUSED
    except (OSError, BatchRequestError, RequestMistakeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR
    if other is None:
        return None
    exit_code = other.run_command_line(arguments.given)
    # A signal that ended it gives another code.
    return exit_code if 0 <= exit_code <= EXIT_COMMIT_FAILED else EXIT_ERROR


def _doctor_with_other_python(arguments: argparse.Namespace) -> int | None:
    """As `_run_with_other_python`, but the running Python makes the report when no other one can."""
    if arguments.workspace is None:
        return None
    try:
        other = _other_python_for(arguments)
    except (RefusalError, RequestMistakeError):
        return None  # the report says so
    return None if other is None else other.run_command_line(arguments.given)


def _with_a_deep_stack(run: Callable[[], int]) -> int:
    """The analysis recurses once for each level of the syntax tree, so a long chain of operators needs a deep stack."""
    results: list[int] = []
    previous_stack_size = threading.stack_size(_STACK_SIZE)
    previous_recursion_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(previous_recursion_limit, _RECURSION_LIMIT))
    try:
        thread = threading.Thread(target=lambda: results.append(run()))
        thread.start()
        thread.join()
    finally:
        threading.stack_size(previous_stack_size)
        sys.setrecursionlimit(previous_recursion_limit)
    return results[0] if results else EXIT_ERROR


def _main_reporting_failures(arguments: argparse.Namespace) -> int:
    """Exit code 1 means refused, so a failure of the tool itself must not end with it, as an uncaught exception does."""
    try:
        exit_code = _main(arguments)
        sys.stdout.flush()
    except RecursionError:
        print(
            "error: the code is nested too deeply for riktig-py to analyze.",
            file=sys.stderr,
        )
        return EXIT_ERROR
    except Exception as error:
        if _is_from_a_closed_pipe(error):
            _discard_further_output()
            return EXIT_ERROR
        print(
            f"error: riktig-py failed unexpectedly: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        print(report_issue.crash_line(VERSION), file=sys.stderr)
        return EXIT_ERROR
    return exit_code


def _is_from_a_closed_pipe(error: Exception) -> bool:
    """Windows reports EINVAL for a write to a closed pipe, and no file, as an error about a file would have."""
    return isinstance(error, BrokenPipeError) or (
        sys.platform == "win32"
        and isinstance(error, OSError)
        and error.errno == errno.EINVAL
        and error.filename is None
    )


def _discard_further_output() -> None:
    """The reader, such as `head`, closed the pipe; without this, Python reports the same error again as it exits."""
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, sys.stdout.fileno())
    os.close(null)


def _main_explain(arguments: argparse.Namespace) -> int:
    try:
        explanation = explain(arguments.code)
    except UnknownCodeError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR
    if arguments.json:
        print(json.dumps(explanation, indent=2, ensure_ascii=False))
    else:
        sys.stdout.write(text_of_explanation(explanation))
    return EXIT_SUCCESS


def _main(arguments: argparse.Namespace) -> int:
    if arguments.command == "batch":
        return _main_batch(arguments)
    if arguments.command == "mcp":
        serve_standard_streams()
        return EXIT_SUCCESS
    if arguments.command == "explain-refusal":
        return _main_explain(arguments)
    if arguments.command == "report-issue":
        sys.stdout.write(report_issue.current_draft_issue())
        return EXIT_SUCCESS
    if arguments.command == "doctor":
        exit_code = _doctor_with_other_python(arguments)
        if exit_code is not None:
            return exit_code
        report = doctor.build_report(
            arguments.workspace,
            os.environ,
            Path.cwd(),
            Path.home(),
            newer_version.fetch_dist_tags,
            doctor.python_interpreter(),
            arguments.python,
            getattr(arguments, "source_of_the_version", None),
        )
        sys.stdout.write(doctor.render(report, arguments.json))
        return doctor.exit_code_for(report)
    if arguments.command == "skill":
        sys.stdout.write(_packaged_skill())
        return EXIT_SUCCESS
    if arguments.command == "install":
        skill = _packaged_skill()
        sys.stdout.write(install_instructions_from(skill))
        return EXIT_SUCCESS
    refactoring = REFACTORINGS_BY_NAME[arguments.command]
    if refactoring.is_experimental and not arguments.experimental:
        # The library refuses this too; here it comes before the workspace is read.
        root = str(Path(arguments.workspace).resolve())
        reason = refactoring.experimental_refusal_reason()
        _report_refusal(Refused(root, (reason,)), arguments.json)
        return EXIT_REFUSED
    exit_code = _run_with_other_python(arguments)
    if exit_code is not None:
        return exit_code
    try:
        original, workspace, result = _run(arguments)
    except RefusalError as error:
        _report_error_with_a_code(error, arguments)
        return EXIT_ERROR
    except (UsageError, RequestMistakeError, markers.MarkerError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR
    if not isinstance(result, Success):
        _report_refusal(result, arguments.json)
        return EXIT_REFUSED
    new_texts = {
        path: file.text
        for path, file in workspace.files.items()
        if file.text != original.files[path].text
    }
    new_texts.update(workspace.apply_edits(result.edits))
    original_texts = {
        path: original.files[path].text for path in new_texts if path in original.files
    }
    if arguments.commit:
        refusal = git_commit.refusal_before_applying(workspace, sorted(new_texts))
        if refusal is not None:
            _report_refusal(Refused(result.workspace_root, (refusal,)), arguments.json)
            return EXIT_REFUSED
    exit_code = EXIT_SUCCESS
    if arguments.apply or arguments.commit:
        if not _write(workspace, new_texts):
            return EXIT_ERROR
        if arguments.commit:
            try:
                git_commit.commit_files(
                    workspace.root, sorted(new_texts), result.commit.text
                )
            except git_commit.CommitFailedError as error:
                warning = RefactoringWarning("commit-failed", str(error))
                result = replace(result, warnings=(*result.warnings, warning))
                exit_code = EXIT_COMMIT_FAILED
        if not arguments.json:
            print(f"applied changes to {len(new_texts)} file(s)")
    elif not arguments.json:
        sys.stdout.write(unified_diff(original_texts, new_texts))
    if arguments.json:
        print(json.dumps(to_json(result), indent=2, ensure_ascii=False))
    else:
        if arguments.commit_message:
            print(result.commit.text, end="")
        if result.replaced_occurrences is not None:
            print(
                _describe_occurrences(result.replaced_occurrences, arguments.command),
                file=sys.stderr,
            )
        _print_warnings(result)
    return exit_code


def _describe_occurrences(count: int, refactoring: str) -> str:
    scope = "file" if refactoring == "extract-constant" else "function"
    if count == 1:
        return f"the selection is the only occurrence in the {scope}"
    return f"all {count} occurrences in the {scope}"


def _report_error_with_a_code(
    error: RefusalError, arguments: argparse.Namespace
) -> None:
    """An error such as a file that does not parse, which stops the command with exit code 2; with `--json`, as a
    refused result, so that a caller reading JSON gets its code.
    """
    if arguments.json:
        root = str(Path(arguments.workspace).resolve())
        print(
            json.dumps(
                to_json(Refused(root, (error.to_reason(),))),
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print(f"error: {error}", file=sys.stderr)


def _report_refusal(result: Refused, as_json: bool) -> None:
    if as_json:
        print(json.dumps(to_json(result), indent=2, ensure_ascii=False))
    else:
        print(_describe_refusal(result), file=sys.stderr)


def _packaged_skill() -> str:
    return Path(__file__).with_name("SKILL.md").read_text(encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
