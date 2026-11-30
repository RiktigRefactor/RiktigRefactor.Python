"""The `riktig-py` command line (see docs/command-line.md)."""

import argparse
import json
import re
import sys
from collections.abc import Sequence
from importlib import resources
from pathlib import Path

from riktigrefactor import markers
from riktigrefactor.batch import BatchRequestError, BatchResult, BatchStatus, parse_actions, run_batch
from riktigrefactor.convert_to_instance_method import convert_to_instance_method
from riktigrefactor.diff import unified_diff
from riktigrefactor.extract_constant import extract_constant
from riktigrefactor.extract_generator import extract_generator
from riktigrefactor.extract_iife import extract_iife
from riktigrefactor.extract_object_from_arguments import extract_object_from_arguments
from riktigrefactor.extract_variable import extract_variable
from riktigrefactor.inline_function import inline_function
from riktigrefactor.inline_variable import inline_variable
from riktigrefactor.move_to_module import move_to_module
from riktigrefactor.move_to_module_level import move_to_module_level
from riktigrefactor.protocol import (
    ALL_DYNAMIC_ACCESSES,
    ConvertToInstanceMethodRequest,
    DynamicAccess,
    ExtractConstantRequest,
    ExtractGeneratorRequest,
    ExtractIifeRequest,
    ExtractObjectFromArgumentsRequest,
    ExtractVariableRequest,
    InlineFunctionRequest,
    InlineVariableRequest,
    Location,
    MoveToModuleLevelRequest,
    MoveToModuleRequest,
    RemoveDeadAssignmentRequest,
    RemoveUnusedImportRequest,
    Position,
    RefusalError,
    RenameRequest,
    IntroduceGuardClauseRequest,
    ReplaceDuplicateFunctionRequest,
    ReplaceParameterWithValueRequest,
    Result,
    ReturnFromEachBranchRequest,
    Success,
    UnrollLoopRequest,
    to_json,
)
from riktigrefactor.introduce_guard_clause import introduce_guard_clause
from riktigrefactor.remove_dead_assignment import remove_dead_assignment
from riktigrefactor.replace_duplicate_function import replace_duplicate_function
from riktigrefactor.remove_unused_import import remove_unused_import
from riktigrefactor.replace_parameter_with_value import replace_parameter_with_value
from riktigrefactor.rename import rename
from riktigrefactor.return_from_each_branch import return_from_each_branch
from riktigrefactor.unroll_loop import unroll_loop
from riktigrefactor.workspace import Workspace

EXIT_SUCCESS = 0
EXIT_REFUSED = 1
EXIT_ERROR = 2

_POSITION = re.compile(r"^(\d+):(\d+)$")
_RANGE = re.compile(r"^(\d+):(\d+)-(\d+):(\d+)$")


_CURSOR_REFACTORINGS = {
    "inline-variable": (InlineVariableRequest, inline_variable),
    "move-to-module-level": (MoveToModuleLevelRequest, move_to_module_level),
    "remove-dead-assignment": (RemoveDeadAssignmentRequest, remove_dead_assignment),
    "return-from-each-branch": (ReturnFromEachBranchRequest, return_from_each_branch),
    "replace-parameter-with-value": (ReplaceParameterWithValueRequest, replace_parameter_with_value),
    "introduce-guard-clause": (IntroduceGuardClauseRequest, introduce_guard_clause),
    "unroll-loop": (UnrollLoopRequest, unroll_loop),
    "remove-unused-import": (RemoveUnusedImportRequest, remove_unused_import),
}


class UsageError(Exception):
    pass


def _parse_position(text: str) -> Position:
    match = _POSITION.match(text)
    if match is None:
        raise UsageError(f"{text!r} is not a position; write LINE:COLUMN, such as 12:5.")
    return Position(int(match.group(1)), int(match.group(2)))


def _parse_range(text: str) -> tuple[Position, Position]:
    match = _RANGE.match(text)
    if match is None:
        raise UsageError(f"{text!r} is not a range; write LINE:COLUMN-LINE:COLUMN, such as 12:5-14:20.")
    line1, column1, line2, column2 = (int(group) for group in match.groups())
    return Position(line1, column1), Position(line2, column2)


def _command_line_flag(access: DynamicAccess) -> str:
    return "--" + re.sub("([A-Z])", r"-\1", access.value).lower()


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
            help="a regular expression for the code you mean to change; refuse if the location holds something else",
        )

    def add_cursor_command(name: str, help_text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text)
        add_common_arguments(command)
        command.add_argument("--at", help="the cursor, LINE:COLUMN; omit it to use a marker in the file")
        return command

    rename_command = add_cursor_command("rename", "rename a symbol and its references")
    rename_command.add_argument("--new-name", required=True)
    rename_command.add_argument(
        "--allow-dynamic-access",
        action="store_true",
        help="rename even if eval, getattr, locals(), or the like may use the name by its spelling; this can change behavior",
    )
    for access in DynamicAccess:
        rename_command.add_argument(
            _command_line_flag(access),
            action="append_const",
            const=access,
            dest="allowed_dynamic_accesses",
            help=f"the part of --allow-dynamic-access that the protocol calls {access.value}",
        )

    rename_command.add_argument(
        "--allow-open-class",
        action="store_true",
        help="rename self.name even if the class is used other than by calling it; this can change behavior",
    )

    add_cursor_command("move-to-module-level", "move a nested function that captures nothing to module level")
    add_cursor_command("inline-variable", "replace a variable that is assigned once with its value")
    convert_command = add_cursor_command(
        "convert-to-instance-method", "make a module-level function a method of the class whose self its calls pass"
    )
    convert_command.add_argument("--receiver", required=True, help="the parameter that becomes the receiver")
    convert_command.add_argument(
        "--allow-open-class",
        action="store_true",
        help="convert even if the class is used other than by calling it; this can change behavior",
    )
    add_cursor_command("remove-dead-assignment", "delete an assignment to a variable that is never read")
    add_cursor_command("return-from-each-branch", "return the value from each branch instead of assigning a variable")
    add_cursor_command(
        "replace-parameter-with-value", "drop a parameter that every call passes the same literal, assigning it in the body"
    )
    add_cursor_command("unroll-loop", "replace a small for loop over literal values with a copy of its body per value")
    add_cursor_command("remove-unused-import", "delete an import of a name that nothing uses")
    add_cursor_command("introduce-guard-clause", "un-nest an if by leaving early")
    duplicate_command = add_cursor_command(
        "replace-duplicate-function", "call an identical function instead of the one at the cursor, and delete it"
    )
    duplicate_command.add_argument("--keep", required=True, help="the name of the function to keep, in the same file")
    move_command = add_cursor_command("move-to-module", "move a module-level function to another module")
    move_command.add_argument("--target", required=True, help="the dotted name of the module to move it to")
    object_command = add_cursor_command(
        "extract-object-from-arguments", "group parameters of a function into a new frozen dataclass"
    )
    object_command.add_argument("--parameter", action="append", required=True, help="a parameter to group (repeatable)")
    object_command.add_argument("--type-name", required=True)
    object_command.add_argument("--parameter-name")
    inline_function_command = add_cursor_command("inline-function", "replace a call of a function with its body")
    inline_function_command.add_argument(
        "--inline-all", action="store_true", help="inline every call of the function and delete its def"
    )
    inline_function_command.add_argument(
        "--new-local-name",
        action="append",
        default=[],
        metavar="OLD=NEW",
        help="the name in the caller of a parameter or local of the function (repeatable)",
    )

    extract_command = commands.add_parser("extract-iife", help="wrap a selection in an immediately-invoked function")
    add_common_arguments(extract_command)
    extract_command.add_argument("--range", help="the selection, LINE:COLUMN-LINE:COLUMN; omit it to use markers in the file")

    generator_command = commands.add_parser("extract-generator", help="move statements that yield into a nested generator")
    add_common_arguments(generator_command)
    generator_command.add_argument("--range", help="the statements, LINE:COLUMN-LINE:COLUMN; omit it to use markers in the file")

    constant_command = commands.add_parser(
        "extract-constant", help="move a literal to a new module-level constant, and use its name in its place"
    )
    add_common_arguments(constant_command)
    constant_command.add_argument("--range", help="the literal, LINE:COLUMN-LINE:COLUMN; omit it to use markers in the file")
    constant_command.add_argument("--name", required=True, help="the name of the new constant")
    constant_command.add_argument(
        "--also",
        action="append",
        metavar="RANGE",
        help="another literal in the same file, written the same, to replace with the constant; may be repeated",
    )

    extract_variable_command = commands.add_parser(
        "extract-variable", help="assign an expression to a new variable just before its statement"
    )
    add_common_arguments(extract_variable_command)
    extract_variable_command.add_argument(
        "--range", help="the expression, LINE:COLUMN-LINE:COLUMN; omit it to use markers in the file"
    )
    extract_variable_command.add_argument("--new-name", required=True)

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


def _marked_selection(workspace: Workspace, file: str | None) -> tuple[Workspace, str, markers.Selection]:
    candidates = [workspace.file(file).path] if file else list(workspace.files)
    found = []
    for path in candidates:
        stripped, selection = markers.strip_markers(workspace.files[path].text)
        if selection is not None:
            found.append((path, stripped, selection))
    if len(found) != 1:
        raise UsageError("Give --at or --range, or mark the selection in exactly one file.")
    path, stripped, selection = found[0]
    return workspace.with_texts({path: stripped}), path, selection


def _run(arguments: argparse.Namespace) -> tuple[Workspace, Workspace, Result]:
    original = Workspace.load(arguments.workspace)
    workspace = original
    is_cursor_command = hasattr(arguments, "at")
    if is_cursor_command:
        explicit = _parse_position(arguments.at) if arguments.at else None
        selection_start = selection_end = explicit
    else:
        explicit_range = _parse_range(arguments.range) if arguments.range else None
        selection_start, selection_end = explicit_range if explicit_range else (None, None)
    if selection_start is None or selection_end is None:
        workspace, file, selection = _marked_selection(original, arguments.file)
        selection_start, selection_end = selection.start, selection.end
    else:
        if not arguments.file:
            raise UsageError("--file is required with --at or --range.")
        file = original.file(arguments.file).path
    if arguments.command == "rename":
        if arguments.allow_dynamic_access:
            allowed_dynamic_accesses = ALL_DYNAMIC_ACCESSES
        else:
            allowed_dynamic_accesses = frozenset(arguments.allowed_dynamic_accesses or ())
        request = RenameRequest(
            file,
            selection_start,
            arguments.new_name,
            allowed_dynamic_accesses,
            arguments.allow_open_class,
            arguments.selection_pattern,
        )
        result = rename(request, workspace)
    elif arguments.command == "convert-to-instance-method":
        convert_request = ConvertToInstanceMethodRequest(
            file, selection_start, arguments.receiver, arguments.allow_open_class, arguments.selection_pattern
        )
        result = convert_to_instance_method(convert_request, workspace)
    elif arguments.command == "extract-constant":
        also = tuple(Location(file, *_parse_range(text)) for text in arguments.also or ())
        constant_request = ExtractConstantRequest(
            file, selection_start, selection_end, arguments.name, also, arguments.selection_pattern
        )
        result = extract_constant(constant_request, workspace)
    elif arguments.command == "replace-duplicate-function":
        duplicate_request = ReplaceDuplicateFunctionRequest(
            file, selection_start, arguments.keep, arguments.selection_pattern
        )
        result = replace_duplicate_function(duplicate_request, workspace)
    elif arguments.command == "move-to-module":
        move_request = MoveToModuleRequest(file, selection_start, arguments.target, arguments.selection_pattern)
        result = move_to_module(move_request, workspace)
    elif arguments.command == "extract-object-from-arguments":
        object_request = ExtractObjectFromArgumentsRequest(
            file,
            selection_start,
            tuple(arguments.parameter),
            arguments.type_name,
            arguments.parameter_name,
            arguments.selection_pattern,
        )
        result = extract_object_from_arguments(object_request, workspace)
    elif arguments.command == "inline-function":
        new_local_names = {}
        for pair in arguments.new_local_name:
            old, separator, new = pair.partition("=")
            if not separator:
                raise UsageError(f"{pair!r} is not OLD=NEW.")
            new_local_names[old] = new
        inline_request = InlineFunctionRequest(
            file, selection_start, arguments.inline_all, new_local_names, arguments.selection_pattern
        )
        result = inline_function(inline_request, workspace)
    elif arguments.command == "extract-generator":
        generator_request = ExtractGeneratorRequest(file, selection_start, selection_end, arguments.selection_pattern)
        result = extract_generator(generator_request, workspace)
    elif arguments.command == "extract-iife":
        extract_request = ExtractIifeRequest(file, selection_start, selection_end, arguments.selection_pattern)
        result = extract_iife(extract_request, workspace)
    elif arguments.command == "extract-variable":
        extract_variable_request = ExtractVariableRequest(
            file, selection_start, selection_end, arguments.new_name, arguments.selection_pattern
        )
        result = extract_variable(extract_variable_request, workspace)
    else:
        request_class, refactoring = _CURSOR_REFACTORINGS[arguments.command]
        result = refactoring(request_class(file, selection_start, arguments.selection_pattern), workspace)
    return original, workspace, result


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
        original_texts = {path: workspace.files[path].text for path in new_texts}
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
    original_texts = {path: original.files[path].text for path in new_texts}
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
