"""Request and result types of the RiktigRefactor protocol (see the specification's request-and-result-protocol.md).

Lines and columns are 1-based; columns count Unicode scalar values (Python `str` indexes).
Every `file` is relative to the workspace root and uses "/" as the separator.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import wraps
from typing import TYPE_CHECKING, Any, ClassVar, Union

from riktigrefactor.string_enum import StrEnum

if TYPE_CHECKING:
    from riktigrefactor.commit_message import CommitMessage


class RefusalCodes:
    """Codes shared by every refactoring; refusal-codes.md at the repository root is the source of truth."""

    INTERNAL_VERIFICATION_FAILED = "internal-verification-failed"
    NO_SYMBOL = "no-symbol"
    INVALID_SELECTION = "invalid-selection"
    FILE_NOT_PARSEABLE = "file-not-parseable"
    NESTED_TOO_DEEPLY = "nested-too-deeply"
    UNSUPPORTED_ENCODING = "unsupported-encoding"
    AMBIGUOUS_MODULE_NAME = "ambiguous-module-name"
    UNSUPPORTED_SCOPING = "unsupported-scoping"
    NOT_IMPLEMENTED = "not-implemented"
    EXPERIMENTAL_REFACTORING = "experimental-refactoring"
    SELECTION_PATTERN_MISMATCH = "selection-pattern-mismatch"
    INVALID_SELECTION_PATTERN = "invalid-selection-pattern"
    PATTERN_NOT_FOUND = "pattern-not-found"
    PATTERN_AMBIGUOUS = "pattern-ambiguous"
    MODULE_MAY_HAVE_ANOTHER_NAME = "module-may-have-another-name"
    BINDING_CANNOT_BE_FOLLOWED = "binding-cannot-be-followed"
    RUNTIME_PROTOCOL_NAME = "runtime-protocol-name"
    PYTHON_VERSION_NEEDED = "python-version-needed"
    PYTHON_NOT_AVAILABLE = "python-not-available"
    NOT_A_GIT_REPOSITORY = "not-a-git-repository"
    UNCOMMITTED_CHANGES = "uncommitted-changes"
    COMMIT_UNSUPPORTED_FOR_BATCH = "commit-unsupported-for-batch"


@dataclass(frozen=True, order=True)
class Position:
    line: int
    column: int

    def to_json(self) -> dict[str, int]:
        return {"line": self.line, "column": self.column}


@dataclass(frozen=True)
class Location:
    file: str
    start: Position
    end: Position
    selection_pattern: str | None = None

    def to_json(self) -> dict[str, Any]:
        result = {
            "file": self.file,
            "start": self.start.to_json(),
            "end": self.end.to_json(),
        }
        if self.selection_pattern is not None:
            result["selectionPattern"] = self.selection_pattern
        return result


@dataclass(frozen=True)
class LocationToFind:
    """A location that only its pattern gives: the pattern's one group is the target."""

    file: str
    selection_pattern: str

    def to_json(self) -> dict[str, Any]:
        return {"file": self.file, "selectionPattern": self.selection_pattern}


GivenLocation = Union[Location, LocationToFind]
"""A further location of a request; selection_pattern.with_further_locations_found finds those to find."""


@dataclass(frozen=True)
class TextEdit:
    file: str
    start: Position
    end: Position
    new_text: str

    def to_json(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "start": self.start.to_json(),
            "end": self.end.to_json(),
            "newText": self.new_text,
        }


@dataclass(frozen=True)
class RefactoringWarning:
    code: str
    message: str
    location: Location | None = None

    def to_json(self) -> dict[str, Any]:
        result: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.location is not None:
            result["location"] = self.location.to_json()
        return result


@dataclass(frozen=True)
class Reason:
    code: str
    message: str
    location: Location | None = None
    suggestion: str | None = None

    def to_json(self) -> dict[str, Any]:
        result: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.location is not None:
            result["location"] = self.location.to_json()
        if self.suggestion is not None:
            result["suggestion"] = self.suggestion
        return result


@dataclass(frozen=True)
class Success:
    workspace_root: str
    edits: tuple[TextEdit, ...]
    warnings: tuple[RefactoringWarning, ...] = ()
    commit: CommitMessage | None = None
    replaced_occurrences: int | None = None
    """How many occurrences a request with `allOccurrences` replaced, counting the selection."""
    status: str = field(default="success", init=False)

    def to_json(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "status": "success",
            "workspaceRoot": self.workspace_root,
            "edits": [edit.to_json() for edit in self.edits],
            "warnings": [warning.to_json() for warning in self.warnings],
        }
        if self.replaced_occurrences is not None:
            result["replacedOccurrences"] = self.replaced_occurrences
        if self.commit is not None:
            result["commit"] = self.commit.to_json()
        return result


@dataclass(frozen=True)
class Refused:
    workspace_root: str
    reasons: tuple[Reason, ...]
    status: str = field(default="refused", init=False)

    def to_json(self) -> dict[str, Any]:
        return {
            "status": "refused",
            "workspaceRoot": self.workspace_root,
            "reasons": [reason.to_json() for reason in self.reasons],
        }


Result = Union[Success, Refused]


def to_json(result: Result) -> dict[str, Any]:
    return result.to_json()


class DynamicAccess(StrEnum):
    """A kind of code that may use a name by its spelling; each value is the option that lets Rename proceed anyway."""

    LOCALS = "allowLocalsAccess"
    GLOBALS = "allowGlobalsAccess"
    EVAL = "allowEvalAccess"
    FRAMES = "allowFramesAccess"
    GETATTR = "allowGetattrAccess"
    NAMESPACE_DICT = "allowNamespaceDictAccess"
    STAR_IMPORT = "allowStarImportAccess"
    KWARGS = "allowKwargsAccess"
    MATCHING_STRINGS = "allowMatchingStringsAccess"
    MAIN_IMPORT = "allowMainImportAccess"
    SYS_MODULES = "allowSysModulesAccess"
    IMPORT_MODULE = "allowImportModuleAccess"


ALL_DYNAMIC_ACCESSES = frozenset(DynamicAccess)
ALL_DYNAMIC_ACCESSES_OPTION = "allowDynamicAccess"


def allowed_dynamic_accesses_from_options(
    options: dict[str, Any],
) -> frozenset[DynamicAccess]:
    """Raises `ValueError` for an option that is not true or false."""
    for name in (ALL_DYNAMIC_ACCESSES_OPTION, *DynamicAccess):
        if not isinstance(options.get(name, False), bool):
            raise ValueError(f'the option "{name}" is true or false.')
    if options.get(ALL_DYNAMIC_ACCESSES_OPTION):
        return ALL_DYNAMIC_ACCESSES
    return frozenset(access for access in DynamicAccess if options.get(access))


ALLOW_FEWER_EVALUATIONS_OPTION = "allowFewerEvaluations"


def allow_fewer_evaluations_from_options(options: dict[str, Any]) -> bool:
    """Raises `ValueError` for an option that is not true or false."""
    allow_fewer_evaluations = options.get(ALLOW_FEWER_EVALUATIONS_OPTION, False)
    if not isinstance(allow_fewer_evaluations, bool):
        raise ValueError(
            f'the option "{ALLOW_FEWER_EVALUATIONS_OPTION}" is true or false.'
        )
    return allow_fewer_evaluations


ALLOW_OPEN_CLASS_OPTION = "allowOpenClass"


def allow_open_class_from_options(options: dict[str, Any]) -> bool:
    """Raises `ValueError` for an option that is not true or false."""
    allow_open_class = options.get(ALLOW_OPEN_CLASS_OPTION, False)
    if not isinstance(allow_open_class, bool):
        raise ValueError(f'the option "{ALLOW_OPEN_CLASS_OPTION}" is true or false.')
    return allow_open_class


TRUST_TYPE_HINTS_OPTION = "trustTypeHints"


@dataclass(frozen=True)
class RenameRequest:
    file: str
    position: Position
    new_name: str
    allowed_dynamic_accesses: frozenset[DynamicAccess] = frozenset()
    allow_open_class: bool = False
    selection_pattern: str | None = None
    trust_type_hints: bool = False

    def to_json(self, workspace: str) -> dict[str, Any]:
        location = Location(
            self.file, self.position, self.position, self.selection_pattern
        )
        options: dict[str, Any] = {"newName": self.new_name}
        if self.trust_type_hints:
            options[TRUST_TYPE_HINTS_OPTION] = True
        if self.allowed_dynamic_accesses == ALL_DYNAMIC_ACCESSES:
            options[ALL_DYNAMIC_ACCESSES_OPTION] = True
        else:
            options.update(
                {access.value: True for access in sorted(self.allowed_dynamic_accesses)}
            )
        if self.allow_open_class:
            options[ALLOW_OPEN_CLASS_OPTION] = True
        return {
            "refactoring": "rename",
            "workspace": workspace,
            "location": location.to_json(),
            "options": options,
        }


@dataclass(frozen=True)
class ExtractIifeRequest:
    file: str
    start: Position
    end: Position
    selection_pattern: str | None = None
    new_name: str | None = None
    """The local variable that holds the function, with `all_occurrences`."""
    all_occurrences: bool = False

    def __post_init__(self) -> None:
        if self.all_occurrences != (self.new_name is not None):
            raise RequestMistakeError(
                f"{ALL_OCCURRENCES_OPTION} (--all) and newName (--new-name) go together: the name is that of the "
                "function that every occurrence calls."
            )

    def to_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if self.all_occurrences:
            options = {"newName": self.new_name, ALL_OCCURRENCES_OPTION: True}
        return {
            "refactoring": "extract-iife",
            "workspace": workspace,
            "location": Location(
                self.file, self.start, self.end, self.selection_pattern
            ).to_json(),
            "options": options,
        }


EXPERIMENTAL_OPTION = "experimental"
PYTHON_OPTION = "python"
"""Every refactoring takes it: the version of Python to check against (see python_version.py). The interfaces read it,
and start the tool with that Python; the library checks against the Python that runs it."""
ALLOW_CALLER_INFO_CHANGES_OPTION = "allowCallerInfoChanges"
"""Every refactoring but Rename takes it, and it changes nothing: Python has no caller information. Accepting it lets one
request work with the tool of every language."""


class _ExperimentalRequest:
    """A request for an experimental refactoring, which runs only when `experimental` is true."""

    def to_json(self, workspace: str) -> dict[str, Any]:
        result = self._request_json(workspace)
        if self.experimental:
            result["options"] = {**result["options"], EXPERIMENTAL_OPTION: True}
        return result


@dataclass(frozen=True)
class CursorRequest(_ExperimentalRequest):
    """A request that is only a refactoring and a cursor."""

    file: str
    position: Position
    selection_pattern: str | None = None
    refactoring: ClassVar[str]
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        return {
            "refactoring": self.refactoring,
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": {},
        }


class MoveToModuleLevelRequest(CursorRequest):
    refactoring = "move-to-module-level"


class RemoveDeadAssignmentRequest(CursorRequest):
    refactoring = "remove-dead-assignment"


class InlineVariableRequest(CursorRequest):
    refactoring = "inline-variable"


class ReturnFromEachBranchRequest(CursorRequest):
    refactoring = "return-from-each-branch"


class ReplaceParameterWithValueRequest(CursorRequest):
    refactoring = "replace-parameter-with-value"


ALLOW_EARLIER_RELEASE_OPTION = "allowEarlierRelease"
USE_DEFAULT_VALUE_OPTION = "useDefaultValue"


@dataclass(frozen=True)
class RemoveUnusedReturnedValueRequest(CursorRequest):
    allow_earlier_release: bool = False
    refactoring = "remove-unused-returned-value"

    def _request_json(self, workspace: str) -> dict[str, Any]:
        result = super()._request_json(workspace)
        if self.allow_earlier_release:
            result["options"] = {ALLOW_EARLIER_RELEASE_OPTION: True}
        return result


TYPE_OPTION = "type"
TYPES_OPTION = "types"
TYPE_IMPORTS_OPTION = "typeImports"
ALLOW_ANNOTATION_READERS_OPTION = "allowAnnotationReaders"


@dataclass(frozen=True)
class AnnotationRequest(CursorRequest):
    type: str | None = None
    """The type of the parameter that the cursor is on, or of what the function returns whose name it is on."""
    types: tuple[tuple[str, str], ...] = ()
    """Pairs of a parameter's name, or `return`, and a type, for the function whose name the cursor is on."""
    allow_annotation_readers: bool = False
    type_imports: tuple[str, ...] = ()
    """Import statements that the types need, which are written under `if TYPE_CHECKING:`."""

    def _request_json(self, workspace: str) -> dict[str, Any]:
        result = super()._request_json(workspace)
        options: dict[str, Any] = result["options"]
        if self.type is not None:
            options[TYPE_OPTION] = self.type
        if self.types:
            options[TYPES_OPTION] = dict(self.types)
        if self.type_imports:
            options[TYPE_IMPORTS_OPTION] = list(self.type_imports)
        if self.allow_annotation_readers:
            options[ALLOW_ANNOTATION_READERS_OPTION] = True
        return result


@dataclass(frozen=True)
class AddTypeAnnotationRequest(AnnotationRequest):
    refactoring = "add-type-annotation"


@dataclass(frozen=True)
class ChangeTypeAnnotationRequest(AnnotationRequest):
    refactoring = "change-type-annotation"


class AddOverrideMarkerRequest(CursorRequest):
    refactoring = "add-override-marker"


@dataclass(frozen=True)
class IntroduceParameterRequest(_ExperimentalRequest):
    file: str
    start: Position
    end: Position
    new_name: str
    selection_pattern: str | None = None
    use_default_value: bool = False
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {"newName": self.new_name}
        if self.use_default_value:
            options[USE_DEFAULT_VALUE_OPTION] = True
        return {
            "refactoring": "introduce-parameter",
            "workspace": workspace,
            "location": Location(
                self.file, self.start, self.end, self.selection_pattern
            ).to_json(),
            "options": options,
        }


NEW_TEXT_OPTION = "newText"


@dataclass(frozen=True)
class ChangeCommentRequest(_ExperimentalRequest):
    file: str
    start: Position
    end: Position
    new_text: str
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        return {
            "refactoring": "change-comment",
            "workspace": workspace,
            "location": Location(
                self.file, self.start, self.end, self.selection_pattern
            ).to_json(),
            "options": {NEW_TEXT_OPTION: self.new_text},
        }


@dataclass(frozen=True)
class RemoveCommentRequest(_ExperimentalRequest):
    file: str
    start: Position
    end: Position
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        return {
            "refactoring": "remove-comment",
            "workspace": workspace,
            "location": Location(
                self.file, self.start, self.end, self.selection_pattern
            ).to_json(),
            "options": {},
        }


class UnrollLoopRequest(CursorRequest):
    refactoring = "unroll-loop"


class IntroduceGuardClauseRequest(CursorRequest):
    refactoring = "introduce-guard-clause"


class SimplifyConstantConditionRequest(CursorRequest):
    refactoring = "simplify-constant-condition"


class SplitAndConditionRequest(CursorRequest):
    refactoring = "split-and-condition"


class JoinNestedIfsRequest(CursorRequest):
    refactoring = "join-nested-ifs"


class CollapseElseIfRequest(CursorRequest):
    refactoring = "collapse-else-if"


class ExpandElseIfRequest(CursorRequest):
    refactoring = "expand-else-if"


class ConsolidateDuplicateConditionalFragmentsRequest(CursorRequest):
    refactoring = "consolidate-duplicate-conditional-fragments"


class MoveStatementIntoBranchesRequest(CursorRequest):
    refactoring = "move-statement-into-branches"


ALLOW_CUSTOM_EQUALITY_OPTION = "allowCustomEquality"


def allow_custom_equality_from_options(options: dict[str, Any]) -> bool:
    """Raises `ValueError` for an option that is not true or false."""
    allow_custom_equality = options.get(ALLOW_CUSTOM_EQUALITY_OPTION, False)
    if not isinstance(allow_custom_equality, bool):
        raise ValueError(
            f'the option "{ALLOW_CUSTOM_EQUALITY_OPTION}" is true or false.'
        )
    return allow_custom_equality


ALLOW_UNPROVEN_BOOLEAN_OPTION = "allowUnprovenBoolean"


@dataclass(frozen=True)
class RemoveEmptyConditionalRequest(_ExperimentalRequest):
    file: str
    position: Position
    allow_custom_equality: bool = False
    allow_unproven_boolean: bool = False
    allow_fewer_evaluations: bool = False
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if self.allow_custom_equality:
            options[ALLOW_CUSTOM_EQUALITY_OPTION] = True
        if self.allow_unproven_boolean:
            options[ALLOW_UNPROVEN_BOOLEAN_OPTION] = True
        if self.allow_fewer_evaluations:
            options[ALLOW_FEWER_EVALUATIONS_OPTION] = True
        return {
            "refactoring": "remove-empty-conditional",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


@dataclass(frozen=True)
class ChainExclusiveIfsRequest(_ExperimentalRequest):
    file: str
    position: Position
    allow_custom_equality: bool = False
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if self.allow_custom_equality:
            options[ALLOW_CUSTOM_EQUALITY_OPTION] = True
        return {
            "refactoring": "chain-exclusive-ifs",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


CONDITION_OPTION = "condition"


@dataclass(frozen=True)
class IntroduceEmptyConditionalRequest(_ExperimentalRequest):
    file: str
    position: Position
    condition: str
    allow_custom_equality: bool = False
    selection_pattern: str | None = None
    experimental: bool = False
    allow_unproven_boolean: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {CONDITION_OPTION: self.condition}
        if self.allow_custom_equality:
            options[ALLOW_CUSTOM_EQUALITY_OPTION] = True
        if self.allow_unproven_boolean:
            options[ALLOW_UNPROVEN_BOOLEAN_OPTION] = True
        return {
            "refactoring": "introduce-empty-conditional",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


def condition_from_options(options: dict[str, Any]) -> str:
    """Raises `ValueError` for an option that is missing or not a string."""
    condition = options.get(CONDITION_OPTION)
    if not isinstance(condition, str):
        raise ValueError(f'the option "{CONDITION_OPTION}" is required, a string.')
    return condition


@dataclass(frozen=True)
class ReplaceConditionWithKnownValueRequest(_ExperimentalRequest):
    file: str
    start: Position
    end: Position
    allow_custom_equality: bool = False
    selection_pattern: str | None = None
    experimental: bool = False
    allow_unproven_boolean: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if self.allow_custom_equality:
            options[ALLOW_CUSTOM_EQUALITY_OPTION] = True
        if self.allow_unproven_boolean:
            options[ALLOW_UNPROVEN_BOOLEAN_OPTION] = True
        return {
            "refactoring": "replace-condition-with-known-value",
            "workspace": workspace,
            "location": Location(
                self.file, self.start, self.end, self.selection_pattern
            ).to_json(),
            "options": options,
        }


EXCLUDE_OPTION = "exclude"


@dataclass(frozen=True)
class RemoveUnusedImportRequest(CursorRequest):
    excluded_paths: tuple[str, ...] = ()
    """Files and directories, relative to the workspace root, that the caller asserts are separate programs."""
    refactoring = "remove-unused-import"

    def _request_json(self, workspace: str) -> dict[str, Any]:
        result = super()._request_json(workspace)
        if self.excluded_paths:
            result["options"] = {EXCLUDE_OPTION: list(self.excluded_paths)}
        return result


def excluded_paths_from_options(options: dict[str, Any]) -> tuple[str, ...]:
    """Raises `ValueError` for an option that is not a list of strings."""
    excluded = options.get(EXCLUDE_OPTION, [])
    if not isinstance(excluded, list) or not all(
        isinstance(path, str) for path in excluded
    ):
        raise ValueError(f'the option "{EXCLUDE_OPTION}" is a list of paths.')
    return tuple(excluded)


@dataclass(frozen=True)
class ConvertToInstanceMethodRequest(_ExperimentalRequest):
    file: str
    position: Position
    receiver: str
    allow_open_class: bool = False
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {"receiver": self.receiver}
        if self.allow_open_class:
            options[ALLOW_OPEN_CLASS_OPTION] = True
        return {
            "refactoring": "convert-to-instance-method",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


@dataclass(frozen=True)
class MakeMethodStaticRequest(_ExperimentalRequest):
    file: str
    position: Position
    receiver_name: str | None = None
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if self.receiver_name is not None:
            options["receiverName"] = self.receiver_name
        return {
            "refactoring": "make-method-static",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


@dataclass(frozen=True)
class MoveStaticMemberRequest:
    file: str
    position: Position
    target: str
    selection_pattern: str | None = None
    allow_import_changes: bool = False
    create_target: bool = False
    allow_open_class: bool = False

    def to_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {"target": self.target}
        if self.allow_import_changes:
            options[ALLOW_IMPORT_CHANGES_OPTION] = True
        if self.create_target:
            options[CREATE_TARGET_OPTION] = True
        if self.allow_open_class:
            options[ALLOW_OPEN_CLASS_OPTION] = True
        return {
            "refactoring": "move-static-member",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


@dataclass(frozen=True)
class ExtractObjectFromArgumentsRequest(_ExperimentalRequest):
    file: str
    position: Position
    parameters: tuple[str, ...]
    type_name: str
    parameter_name: str | None = None
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {
            "parameters": list(self.parameters),
            "typeName": self.type_name,
        }
        if self.parameter_name is not None:
            options["parameterName"] = self.parameter_name
        return {
            "refactoring": "extract-object-from-arguments",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


def parameter_object_options_from(
    options: dict[str, Any],
) -> tuple[tuple[str, ...], str, str | None]:
    """Raises `ValueError` for a missing or malformed option."""
    parameters = options.get("parameters")
    type_name = options.get("typeName")
    parameter_name = options.get("parameterName")
    if not isinstance(parameters, list) or not all(
        isinstance(name, str) for name in parameters
    ):
        raise ValueError('the option "parameters" is a list of names.')
    if not isinstance(type_name, str) or not (
        parameter_name is None or isinstance(parameter_name, str)
    ):
        raise ValueError('the options "typeName" and "parameterName" are names.')
    return tuple(parameters), type_name, parameter_name


PARAMETERS_OPTION = "parameters"
ALLOW_EVALUATION_ORDER_CHANGES_OPTION = "allowEvaluationOrderChanges"


@dataclass(frozen=True)
class ReorderParametersRequest(_ExperimentalRequest):
    file: str
    position: Position
    parameters: tuple[str, ...]
    """The names of all the parameters, in the new order."""
    allow_evaluation_order_changes: bool = False
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {PARAMETERS_OPTION: list(self.parameters)}
        if self.allow_evaluation_order_changes:
            options[ALLOW_EVALUATION_ORDER_CHANGES_OPTION] = True
        return {
            "refactoring": "reorder-parameters",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


def parameters_in_new_order_from(options: dict[str, Any]) -> tuple[str, ...]:
    """Raises `ValueError` for an option that is not a list of names."""
    parameters = options.get(PARAMETERS_OPTION)
    if not isinstance(parameters, list) or not all(
        isinstance(name, str) for name in parameters
    ):
        raise ValueError(f'the option "{PARAMETERS_OPTION}" is a list of names.')
    return tuple(parameters)


ALLOW_IMPORT_CHANGES_OPTION = "allowImportChanges"
CREATE_TARGET_OPTION = "createTarget"


def python_option(options: dict[str, Any]) -> str | None:
    """Raises `ValueError` for an option that is not a string, such as 3.10, which JSON takes for 3.1."""
    value = options.get(PYTHON_OPTION)
    if value is not None and not isinstance(value, str):
        raise ValueError(f'the option "{PYTHON_OPTION}" is a string, such as "3.8".')
    return value


def true_or_false_option(options: dict[str, Any], name: str) -> bool:
    """False when the option is missing; raises `ValueError` for an option that is not true or false."""
    value = options.get(name, False)
    if not isinstance(value, bool):
        raise ValueError(f'the option "{name}" is true or false.')
    return value


@dataclass(frozen=True)
class MoveToModuleRequest(_ExperimentalRequest):
    file: str
    position: Position
    target: str
    selection_pattern: str | None = None
    allow_import_changes: bool = False
    create_target: bool = False
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {"target": self.target}
        if self.allow_import_changes:
            options[ALLOW_IMPORT_CHANGES_OPTION] = True
        if self.create_target:
            options[CREATE_TARGET_OPTION] = True
        return {
            "refactoring": "move-to-module",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


KEEP_OPTION = "keep"
KEEP_NAME_OPTION = "keepName"
"""The older form of `keep`, for a function of the same file."""


@dataclass(frozen=True)
class ReplaceDuplicateFunctionRequest(_ExperimentalRequest):
    file: str
    position: Position
    keep_name: str | None = None
    selection_pattern: str | None = None
    experimental: bool = False
    keep: GivenLocation | None = None
    """The function to keep, instead of `keep_name`."""

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if self.keep is not None:
            options[KEEP_OPTION] = self.keep.to_json()
        if self.keep_name is not None:
            options[KEEP_NAME_OPTION] = self.keep_name
        return {
            "refactoring": "replace-duplicate-function",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


@dataclass(frozen=True)
class ExtractGeneratorRequest(_ExperimentalRequest, ExtractIifeRequest):
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        return {
            **ExtractIifeRequest.to_json(self, workspace),
            "refactoring": "extract-generator",
        }


ALLOW_REPEATED_TRUTH_TESTS_OPTION = "allowRepeatedTruthTests"
ALLOW_ATTRIBUTE_READS_OPTION = "allowAttributeReads"


@dataclass(frozen=True)
class ExtractMethodRequest:
    file: str
    start: Position
    end: Position
    new_name: str
    selection_pattern: str | None = None
    allow_repeated_truth_tests: bool = False

    def to_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {"newName": self.new_name}
        if self.allow_repeated_truth_tests:
            options[ALLOW_REPEATED_TRUTH_TESTS_OPTION] = True
        return {
            "refactoring": "extract-method",
            "workspace": workspace,
            "location": Location(
                self.file, self.start, self.end, self.selection_pattern
            ).to_json(),
            "options": options,
        }


ADDITIONAL_OCCURRENCES_OPTION = "additionalOccurrences"
ALL_OCCURRENCES_OPTION = "allOccurrences"


class _RequestWithOccurrences(_ExperimentalRequest):
    """A request that also replaces other occurrences of the selection: the given ones, or all of them."""

    def __post_init__(self) -> None:
        if self.all_occurrences and self.additional_occurrences:
            raise RequestMistakeError(
                f"{ALL_OCCURRENCES_OPTION} (--all) replaces every occurrence, so it cannot be combined with "
                f"{ADDITIONAL_OCCURRENCES_OPTION} (--also)."
            )

    def _occurrence_options(self) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if self.additional_occurrences:
            options[ADDITIONAL_OCCURRENCES_OPTION] = [
                location.to_json() for location in self.additional_occurrences
            ]
        if self.all_occurrences:
            options[ALL_OCCURRENCES_OPTION] = True
        return options


@dataclass(frozen=True)
class ExtractConstantRequest(_RequestWithOccurrences):
    file: str
    start: Position
    end: Position
    new_name: str
    additional_occurrences: tuple[GivenLocation, ...] = ()
    selection_pattern: str | None = None
    experimental: bool = False
    all_occurrences: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options = {"newName": self.new_name, **self._occurrence_options()}
        return {
            "refactoring": "extract-constant",
            "workspace": workspace,
            "location": Location(
                self.file, self.start, self.end, self.selection_pattern
            ).to_json(),
            "options": options,
        }


def locations_from_json(values: Any, default_file: str) -> tuple[GivenLocation, ...]:
    """Reads a list of protocol locations, whose files are `default_file` unless they say otherwise; raises
    `ValueError` for anything else.
    """
    if not isinstance(values, list):
        raise ValueError("a list of locations is expected.")
    return tuple(location_from_json(value, default_file) for value in values)


def location_from_json(
    value: Any, default_file: str, *, is_cursor: bool = False
) -> GivenLocation:
    """Reads one protocol location, which may leave out `file`, and give only a `selectionPattern` for the rest."""
    try:
        file = value.get("file", default_file)
        pattern = value.get("selectionPattern")
        if not isinstance(file, str) or not isinstance(pattern, (str, type(None))):
            raise TypeError
        if pattern is not None and "start" not in value and "end" not in value:
            return LocationToFind(file, pattern)
        start = Position(int(value["start"]["line"]), int(value["start"]["column"]))
        end = start
        if not is_cursor:
            end = Position(int(value["end"]["line"]), int(value["end"]["column"]))
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        parts = "a start" if is_cursor else "a start and an end"
        raise ValueError(
            f"{value!r} is not a location with {parts}, or with a selectionPattern."
        ) from error
    return Location(file, start, end, pattern)


@dataclass(frozen=True)
class ExtractVariableRequest(_RequestWithOccurrences):
    file: str
    start: Position
    end: Position
    new_name: str
    selection_pattern: str | None = None
    additional_occurrences: tuple[GivenLocation, ...] = ()
    allow_fewer_evaluations: bool = False
    experimental: bool = False
    all_occurrences: bool = False
    allow_repeated_truth_tests: bool = False
    allow_attribute_reads: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options = {"newName": self.new_name, **self._occurrence_options()}
        if self.allow_attribute_reads:
            options[ALLOW_ATTRIBUTE_READS_OPTION] = True
        if self.allow_fewer_evaluations:
            options[ALLOW_FEWER_EVALUATIONS_OPTION] = True
        if self.allow_repeated_truth_tests:
            options[ALLOW_REPEATED_TRUTH_TESTS_OPTION] = True
        return {
            "refactoring": "extract-variable",
            "workspace": workspace,
            "location": Location(
                self.file, self.start, self.end, self.selection_pattern
            ).to_json(),
            "options": options,
        }


@dataclass(frozen=True)
class SplitVariableRequest(_ExperimentalRequest):
    file: str
    position: Position
    new_name: str
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        return {
            "refactoring": "split-variable",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": {"newName": self.new_name},
        }


INLINE_ALL_OPTION = "inlineAll"
NEW_LOCAL_NAMES_OPTION = "newLocalNames"


@dataclass(frozen=True)
class InlineFunctionRequest(_ExperimentalRequest):
    file: str
    position: Position
    inline_all: bool = False
    new_local_names: Mapping[str, str] = field(default_factory=dict)
    """The name in the caller of each parameter or local of the function that should not keep its own name."""
    selection_pattern: str | None = None
    experimental: bool = False

    def _request_json(self, workspace: str) -> dict[str, Any]:
        options: dict[str, Any] = {}
        if self.inline_all:
            options[INLINE_ALL_OPTION] = True
        if self.new_local_names:
            options[NEW_LOCAL_NAMES_OPTION] = dict(self.new_local_names)
        return {
            "refactoring": "inline-function",
            "workspace": workspace,
            "location": Location(
                self.file, self.position, self.position, self.selection_pattern
            ).to_json(),
            "options": options,
        }


def inline_function_options_from(
    options: dict[str, Any],
) -> tuple[bool, dict[str, str]]:
    """Raises `ValueError` for an option of the wrong type."""
    inline_all = options.get(INLINE_ALL_OPTION, False)
    if not isinstance(inline_all, bool):
        raise ValueError(f'the option "{INLINE_ALL_OPTION}" is true or false.')
    new_local_names = options.get(NEW_LOCAL_NAMES_OPTION, {})
    if not isinstance(new_local_names, dict) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in new_local_names.items()
    ):
        raise ValueError(f'the option "{NEW_LOCAL_NAMES_OPTION}" maps names to names.')
    return inline_all, dict(new_local_names)


class RefusalError(Exception):
    """Raised anywhere inside a refactoring to refuse; `returning_refusals` turns it into a `Refused` result."""

    def __init__(
        self,
        code: str,
        message: str,
        location: Location | None = None,
        suggestion: str | None = None,
    ) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.location = location
        self.suggestion = suggestion

    def to_reason(self) -> Reason:
        return Reason(self.code, self.message, self.location, self.suggestion)

    def to_reasons(self) -> tuple[Reason, ...]:
        return (self.to_reason(),)


class RefusalForSeveralReasons(RefusalError):
    def __init__(self, reasons: Sequence[Reason]) -> None:
        first = reasons[0]
        super().__init__(first.code, first.message, first.location, first.suggestion)
        self.reasons = tuple(reasons)

    def to_reasons(self) -> tuple[Reason, ...]:
        return self.reasons


class RequestMistakeError(Exception):
    """The request cannot be acted on, such as one for a file outside the workspace.

    It is not a refusal, which says something about the code: the caller corrects the request, so no `Refused` result holds
    it (see the specification's library-cli-mcp-and-editor-interfaces.md, "Mistakes in a request").
    """


class SemanticModelError(RefusalError):
    """The scope analysis cannot model a construct or disagrees with CPython's `symtable`; refactorings must not proceed."""

    def __init__(self, message: str, location: Location | None = None) -> None:
        super().__init__(RefusalCodes.UNSUPPORTED_SCOPING, message, location)


def nested_too_deeply(file: str) -> RefusalError:
    """The refusal for a `RecursionError`, which is about the caller's stack, not about whether the code is valid."""
    return RefusalError(
        RefusalCodes.NESTED_TOO_DEEPLY,
        f"{file} has code that is nested too deeply to analyze, such as an `if` statement with hundreds of `elif` "
        "clauses.",
        suggestion="Use the command line, or a higher sys.setrecursionlimit in a thread with a large stack.",
    )


def experimental_reason(refactoring: str, location: Location | None = None) -> Reason:
    return Reason(
        RefusalCodes.EXPERIMENTAL_REFACTORING,
        f"{refactoring} is experimental: it might change behavior in cases that nobody has found yet.",
        location,
        f"To run it anyway, set the option {EXPERIMENTAL_OPTION} (--experimental), and check its result.",
    )


def experimental_refactoring(
    refactoring: Callable[[Any, Any], Result],
) -> Callable[[Any, Any], Result]:
    """Decorates `refactoring(request, workspace)` as returning_refusals does, and refuses it unless the request opts in."""
    run_if_opted_in = returning_refusals(refactoring)

    @wraps(refactoring)
    def run(request: Any, workspace: Any) -> Result:
        if not request.experimental:
            name = request.to_json("")["refactoring"]
            return Refused(workspace.root_text, (experimental_reason(name),))
        return run_if_opted_in(request, workspace)

    return run


def returning_refusals(
    refactoring: Callable[[Any, Any], Result],
) -> Callable[[Any, Any], Result]:
    """Decorates `refactoring(request, workspace)` so that a raised `RefusalError` becomes a `Refused` result, and so that
    a result has the warning `comment-lost` for each comment that it drops, unless that is what the caller asked for.

    So does a `RecursionError`: the analysis recurses for each level of the syntax tree, and an `elif` is one level below
    the clause before it.
    """

    @wraps(refactoring)
    def run(request: Any, workspace: Any) -> Result:
        from riktigrefactor.lost_comments import warnings_about_lost_comments

        try:
            result = refactoring(request, workspace)
            is_about_a_comment = isinstance(
                request, (ChangeCommentRequest, RemoveCommentRequest)
            )
            if not isinstance(result, Success) or is_about_a_comment:
                return result
            lost = warnings_about_lost_comments(workspace, result.edits)
            return replace(result, warnings=(*result.warnings, *lost))
        except RefusalError as refusal:
            return Refused(workspace.root_text, refusal.to_reasons())
        except RecursionError:
            reason = nested_too_deeply("A file of the workspace").to_reason()
            return Refused(workspace.root_text, (reason,))

    return run
