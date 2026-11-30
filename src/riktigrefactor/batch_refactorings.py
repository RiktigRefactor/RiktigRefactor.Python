"""The refactorings that batch mode runs by re-running them: every one except Rename, which batch plans and verifies jointly."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from riktigrefactor.convert_to_instance_method import convert_to_instance_method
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
    ConvertToInstanceMethodRequest,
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
    IntroduceGuardClauseRequest,
    ReplaceDuplicateFunctionRequest,
    ReplaceParameterWithValueRequest,
    Result,
    ReturnFromEachBranchRequest,
    UnrollLoopRequest,
    allow_open_class_from_options,
    inline_function_options_from,
    locations_from_json,
    parameter_object_options_from,
)
from riktigrefactor.introduce_guard_clause import introduce_guard_clause
from riktigrefactor.remove_dead_assignment import remove_dead_assignment
from riktigrefactor.replace_duplicate_function import replace_duplicate_function
from riktigrefactor.remove_unused_import import remove_unused_import
from riktigrefactor.replace_parameter_with_value import replace_parameter_with_value
from riktigrefactor.return_from_each_branch import return_from_each_branch
from riktigrefactor.unroll_loop import unroll_loop
from riktigrefactor.workspace import Workspace


@dataclass(frozen=True)
class BatchRefactoring:
    make_request: Callable[[Location, dict[str, Any]], Any]
    """Raises `ValueError` for a missing or malformed option."""
    run: Callable[[Any, Workspace], Result]


def _required_name(options: dict[str, Any], option: str) -> str:
    value = options.get(option)
    if not isinstance(value, str):
        raise ValueError(f"the option \"{option}\" is needed.")
    return value


def _at_cursor(request_class: type, run: Callable[[Any, Workspace], Result]) -> BatchRefactoring:
    return BatchRefactoring(
        lambda location, options: request_class(location.file, location.start, location.selection_pattern), run
    )


BATCH_REFACTORINGS: dict[str, BatchRefactoring] = {
    "extract-iife": BatchRefactoring(
        lambda location, options: ExtractIifeRequest(
            location.file, location.start, location.end, location.selection_pattern
        ),
        extract_iife,
    ),
    "extract-generator": BatchRefactoring(
        lambda location, options: ExtractGeneratorRequest(
            location.file, location.start, location.end, location.selection_pattern
        ),
        extract_generator,
    ),
    "extract-variable": BatchRefactoring(
        lambda location, options: ExtractVariableRequest(
            location.file, location.start, location.end, _required_name(options, "newName"), location.selection_pattern
        ),
        extract_variable,
    ),
    "extract-constant": BatchRefactoring(
        lambda location, options: ExtractConstantRequest(
            location.file,
            location.start,
            location.end,
            _required_name(options, "name"),
            locations_from_json(options.get("additionalOccurrences", [])),
            location.selection_pattern,
        ),
        extract_constant,
    ),
    "convert-to-instance-method": BatchRefactoring(
        lambda location, options: ConvertToInstanceMethodRequest(
            location.file,
            location.start,
            _required_name(options, "receiver"),
            allow_open_class_from_options(options),
            location.selection_pattern,
        ),
        convert_to_instance_method,
    ),
    "replace-duplicate-function": BatchRefactoring(
        lambda location, options: ReplaceDuplicateFunctionRequest(
            location.file, location.start, _required_name(options, "keepName"), location.selection_pattern
        ),
        replace_duplicate_function,
    ),
    "move-to-module": BatchRefactoring(
        lambda location, options: MoveToModuleRequest(
            location.file, location.start, _required_name(options, "target"), location.selection_pattern
        ),
        move_to_module,
    ),
    "extract-object-from-arguments": BatchRefactoring(
        lambda location, options: ExtractObjectFromArgumentsRequest(
            location.file, location.start, *parameter_object_options_from(options), location.selection_pattern
        ),
        extract_object_from_arguments,
    ),
    "inline-function": BatchRefactoring(
        lambda location, options: InlineFunctionRequest(
            location.file, location.start, *inline_function_options_from(options), location.selection_pattern
        ),
        inline_function,
    ),
    "inline-variable": _at_cursor(InlineVariableRequest, inline_variable),
    "move-to-module-level": _at_cursor(MoveToModuleLevelRequest, move_to_module_level),
    "remove-dead-assignment": _at_cursor(RemoveDeadAssignmentRequest, remove_dead_assignment),
    "replace-parameter-with-value": _at_cursor(ReplaceParameterWithValueRequest, replace_parameter_with_value),
    "return-from-each-branch": _at_cursor(ReturnFromEachBranchRequest, return_from_each_branch),
    "introduce-guard-clause": _at_cursor(IntroduceGuardClauseRequest, introduce_guard_clause),
    "unroll-loop": _at_cursor(UnrollLoopRequest, unroll_loop),
    "remove-unused-import": _at_cursor(RemoveUnusedImportRequest, remove_unused_import),
}
