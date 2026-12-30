"""The suggested commit message of a refactoring (the specification's commit-message-generation.md), in Arlo's Commit Notation."""

from __future__ import annotations

import ast
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from riktigrefactor.comment_edits import comment_at
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import (
    ADDITIONAL_OCCURRENCES_OPTION,
    EXPERIMENTAL_OPTION,
    KEEP_OPTION,
    TRUST_TYPE_HINTS_OPTION,
    Location,
    RefusalError,
    RenameRequest,
    Success,
    TextEdit,
)
from riktigrefactor.refactorings import REFACTORINGS_BY_NAME
from riktigrefactor.rename import RenamePlan, plan_rename
from riktigrefactor.selection_pattern import with_further_locations_found
from riktigrefactor.semantics import (
    BINDING_ROLES,
    Occurrence,
    OccurrenceRole,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import is_trivia, statement_start
from riktigrefactor.version import VERSION
from riktigrefactor.warning_kinds import KIND_OF_WARNING, WarningKind
from riktigrefactor.workspace import Workspace

TOOL_NAME = "riktig-py"
PROVEN = "."
BEHAVIOR_MAY_CHANGE = "!"
REFACTORINGS_OF_COMMENTS = {"change-comment", "remove-comment"}


@dataclass(frozen=True)
class CommitMessage:
    subject: str
    body: str
    trailer: str

    @property
    def text(self) -> str:
        return f"{self.subject}\n\n{self.body}\n\n{self.trailer}\n"

    def to_json(self) -> dict[str, str]:
        return {"subject": self.subject, "body": self.body, "trailer": self.trailer}


def commit_message(
    refactoring: str,
    request: Any,
    workspace: Workspace,
    result: Success,
    given_options: dict[str, Any] | None = None,
) -> CommitMessage:
    """`given_options` are the protocol `options` as the request gave them, for the trailer."""
    options = allow_options_relied_on(refactoring, request, workspace, result)
    codes = tuple(warning.code for warning in result.warnings)
    applied = [AppliedAction(refactoring, request, options, codes, given_options)]
    return batch_commit_message(applied, workspace, result.edits)


@dataclass(frozen=True)
class AppliedAction:
    refactoring: str
    request: Any
    """With locations in the original files."""
    allow_options_relied_on: tuple[str, ...]
    warning_codes: tuple[str, ...]
    given_options: dict[str, Any] | None = None
    """None when the request was not given as JSON options."""


def batch_commit_message(
    applied: Sequence[AppliedAction], workspace: Workspace, edits: Sequence[TextEdit]
) -> CommitMessage:
    """One message for all the actions, with a `Refactor:` trailer for each; `edits` are their combined edits."""
    titles = list(dict.fromkeys(title_of(action.refactoring) for action in applied))
    files = {edit.file for edit in edits}
    risk = PROVEN
    changes_only_comments = REFACTORINGS_OF_COMMENTS.issuperset(
        action.refactoring for action in applied
    )
    intention = "c" if changes_only_comments else "r"
    body = f"{', '.join(titles)} across {len(files)} file(s) ({len(edits)} edit(s))."
    options = dict.fromkeys(
        option for action in applied for option in action.allow_options_relied_on
    )
    codes = sorted({code for action in applied for code in action.warning_codes})
    breaking = [
        code
        for code in codes
        if KIND_OF_WARNING[code] is WarningKind.SOMETHING_MAY_BREAK
    ]
    affecting_outside = [
        code
        for code in codes
        if KIND_OF_WARNING[code] is WarningKind.CODE_OUTSIDE_MAY_BE_AFFECTED
    ]
    affecting_other_tools = [
        code
        for code in codes
        if KIND_OF_WARNING[code] is WarningKind.OTHER_TOOLS_MAY_BE_AFFECTED
    ]
    if options or breaking:
        risk = BEHAVIOR_MAY_CHANGE
        why = []
        if options:
            why.append(f"relied on {', '.join(options)}")
        warned = sorted([*breaking, *affecting_outside])
        if warned:
            why.append(f"warned {', '.join(warned)}")
        body += f"\nBehavior may change: {'; '.join(why)}."
    else:
        body = f"Behavior-preserving {body}"
        if affecting_outside:
            body += f"\nCode outside the workspace may be affected: warned {', '.join(affecting_outside)}."
    if affecting_other_tools:
        body += (
            f"\nOther tools may be affected: warned {', '.join(affecting_other_tools)}."
        )
    if len(applied) == 1:
        [action] = applied
        subject = _SUBJECTS[action.refactoring](_Names(workspace, action.request))
    else:
        subject = f"{len(applied)} refactorings: {', '.join(titles)}"
    trailer_lines = [_trailer_line(action, workspace) for action in applied]
    return CommitMessage(
        f"{risk} {intention} {subject}",
        body,
        "\n".join([*trailer_lines, f"Refactor-Tool: {TOOL_NAME} {VERSION}"]),
    )


def allow_options_relied_on(
    refactoring: str, request: Any, workspace: Workspace, result: Success
) -> tuple[str, ...]:
    """The `allow...` options without which the refactoring would be refused, or would make other edits.

    Runs the refactoring again without each option, so that no refactoring has to report which options it used.
    """

    def edits_of(other: Any) -> Sequence[TextEdit] | None:
        found = REFACTORINGS_BY_NAME[refactoring].run(other, workspace)
        return found.edits if isinstance(found, Success) else None

    return _allow_options_needed(refactoring, request, edits_of, result.edits)


def allow_options_of_a_rename_relied_on(
    request: RenameRequest, workspace: Workspace, plan: RenamePlan
) -> tuple[str, ...]:
    """As `allow_options_relied_on`, for a rename of a batch, which may be refused alone, as those of a swap are: so this
    compares only what it plans.
    """
    return _allow_options_needed(
        "rename",
        request,
        lambda other: plan_rename(other, workspace).edits,
        plan.edits,
    )


def _allow_options_needed(
    refactoring: str,
    request: Any,
    edits_of: Callable[[Any], Sequence[TextEdit] | None],
    edits: Sequence[TextEdit],
) -> tuple[str, ...]:
    location = Location(request.file, *_location_of(request))
    needed = dict(request.to_json("")["options"])
    given = [
        name
        for name in needed
        if name.startswith("allow") or name == TRUST_TYPE_HINTS_OPTION
    ]
    for name in given:
        without = {other: value for other, value in needed.items() if other != name}
        other_request = REFACTORINGS_BY_NAME[refactoring].request_from_protocol(
            location, without
        )
        try:
            is_needed = edits_of(other_request) != edits
        except RefusalError:
            is_needed = True
        if not is_needed:
            needed = without
    return tuple(name for name in given if name in needed)


def title_of(refactoring: str) -> str:
    """The refactoring's name as the documentation writes it, such as `Replace Parameter with Value`."""
    if refactoring == "extract-iife":
        return "Extract IIFE"
    if refactoring == "split-and-condition":
        return "Split And-Condition"
    return " ".join(
        word if word in {"from", "into", "to", "with"} else word.capitalize()
        for word in refactoring.split("-")
    )


def _location_of(request: Any) -> tuple[Any, Any]:
    if hasattr(request, "position"):
        return request.position, request.position
    return request.start, request.end


def _trailer_line(action: AppliedAction, workspace: Workspace) -> str:
    request = action.request
    start, end = _location_of(request)
    where = f"{workspace.relative_path(request.file)}:{start.line}:{start.column}"
    if end != start:
        where += f"-{end.line}:{end.column}"
    options = action.given_options
    if options is None:
        options = request.to_json("")["options"]
    options = _with_relative_files(options, workspace)
    options.pop(EXPERIMENTAL_OPTION, None)  # it says nothing about the change
    details = ""
    if options:
        details = " " + json.dumps(
            options, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
    return f"Refactor: {action.refactoring} python {where}{details}"


def _with_relative_files(
    options: dict[str, Any], workspace: Workspace
) -> dict[str, Any]:
    """A copy of the options where the `file` of each location is relative to the workspace root."""

    def relative(location: dict[str, Any]) -> dict[str, Any]:
        if "file" not in location:
            return location
        return {**location, "file": workspace.relative_path(location["file"])}

    result = dict(options)
    if KEEP_OPTION in result:
        result[KEEP_OPTION] = relative(result[KEEP_OPTION])
    if ADDITIONAL_OCCURRENCES_OPTION in result:
        result[ADDITIONAL_OCCURRENCES_OPTION] = [
            relative(location) for location in result[ADDITIONAL_OCCURRENCES_OPTION]
        ]
    return result


class _Names:
    """The qualified names that a subject mentions, in Python's own syntax, found where the request points."""

    def __init__(self, workspace: Workspace, request: Any) -> None:
        self.workspace = workspace
        self.request = request
        self.offset = workspace.file(request.file).offset_of_position(
            _location_of(request)[0]
        )

    def symbol(self) -> str:
        """The qualified name of the symbol at the cursor, as it is where it is defined."""
        occurrence = self._definition_of_symbol_at_cursor()
        return self._qualified(occurrence.symbol.name, occurrence)

    def symbol_where_it_is_defined(self) -> str:
        """As `symbol`, but for a name that an import binds, the name of what it imports."""
        bindings = analyze_workspace(self.workspace)
        occurrence = self._definition_of_symbol_at_cursor()
        origin = bindings.origin_of(occurrence.symbol)
        definitions = bindings.binding_occurrences_of(origin)
        return self._qualified(origin.name, definitions[0])

    def symbol_spelling(self) -> str:
        return self._definition_of_symbol_at_cursor().source_name

    def qualifier_of_symbol(self) -> str:
        return self._qualifier(self._definition_of_symbol_at_cursor())

    def local_in_its_scope(self) -> str:
        """The variable at the cursor and the function that holds it; the variable alone at module level."""
        scope = self.qualifier_of_symbol()
        return f"`{self.symbol_spelling()}`" + (f" in `{scope}`" if scope else "")

    def enclosing(self) -> str:
        """The qualified name of the function or class that holds the selection; empty at module level."""
        return ".".join(
            definition.name
            for definition in self._enclosing_definitions(
                self.request.file, self.offset
            )
        )

    def in_enclosing(self) -> str:
        enclosing = self.enclosing()
        return f" in `{enclosing}`" if enclosing else ""

    def in_commented(self) -> str:
        """The declaration directly below the comment, or else the innermost one around it, or else the file."""
        file = self.workspace.file(self.request.file)
        comment = comment_at(file, self.offset)
        assert comment is not None  # it was changed
        code_before = file.text[: comment.start].rstrip(" \t\f;")
        place = len(code_before) - 1 if comment.is_after_code else comment.start
        column = file.position_of_offset(comment.start).column
        names = []
        for node in ast.walk(file.tree):  # a definition comes before those inside it
            if not isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            start, end = statement_start(file, node), file.end_offset(node)
            first = file.position_of_offset(start)
            is_below = not comment.is_after_code and (first.line, first.column) == (
                comment.last_line + 1,
                column,
            )
            ends_with_the_comment = (
                end <= place
                and first.column < column
                and is_trivia(file.text[end:place])
            )
            if (
                is_below
                or start <= place < end
                or (start < place and ends_with_the_comment)
            ):
                names.append(node.name)
        return f" in `{'.'.join(names) or file.path}`"

    def _definition_of_symbol_at_cursor(self) -> Occurrence:
        bindings = analyze_workspace(self.workspace)
        path = self.workspace.file(self.request.file).path
        at_cursor = bindings.occurrences_at_cursor(path, self.offset)
        occurrence = at_cursor[0]
        definitions = [
            other
            for other in bindings.occurrences_of(occurrence.symbol)
            if other.role in BINDING_ROLES
        ]
        return min(
            definitions,
            key=lambda other: (other.file, other.start_offset),
            default=occurrence,
        )

    def _qualifier(self, occurrence: Occurrence) -> str:
        definitions = self._enclosing_definitions(
            occurrence.file, occurrence.start_offset
        )
        if occurrence.role is OccurrenceRole.DEFINITION:
            definitions = [
                definition
                for definition in definitions
                if definition is not occurrence.node
            ]
        if occurrence.symbol.kind is SymbolKind.ATTRIBUTE:
            classes = [d for d in definitions if isinstance(d, ast.ClassDef)]
            definitions = (
                definitions[: definitions.index(classes[-1]) + 1] if classes else []
            )
        return ".".join(definition.name for definition in definitions)

    def _qualified(self, name: str, occurrence: Occurrence) -> str:
        qualifier = self._qualifier(occurrence)
        return f"{qualifier}.{name}" if qualifier else name

    def returned_value(self) -> str:
        """The name of the value that Remove Unused Returned Value removes, and its function; also from a call."""
        from riktigrefactor.remove_unused_returned_value import returned_value_at

        file = self.workspace.file(self.request.file)
        context = AnalyzedWorkspace(self.workspace, analyze_workspace(self.workspace))
        value = returned_value_at(context, file, self.offset)
        definition = context.bindings.binding_occurrences_of(value.symbol)[0]
        function = f"of `{self._qualified(value.symbol.name, definition)}`"
        names = {
            item.id
            for node in ast.walk(value.function)
            if isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple)
            for item in node.value.elts[value.index : value.index + 1]
            if isinstance(item, ast.Name)
        }
        return f"`{names.pop()}` {function}" if len(names) == 1 else function

    def annotated(self) -> str:
        """The function, or the parameter at the cursor, whose type is added or changed, but not all of several."""
        occurrence = self._definition_of_symbol_at_cursor()
        if occurrence.role is OccurrenceRole.PARAMETER:
            return self.local_in_its_scope()
        return f"`{self.symbol()}`"

    def kept_name(self) -> str:
        """The name of the function that Replace Duplicate Function keeps."""
        request = with_further_locations_found(self.request, self.workspace)
        if request.keep is None:
            return request.keep_name
        file = self.workspace.file(request.keep.file)
        offset = file.offset_of_position(request.keep.start)
        bindings = analyze_workspace(self.workspace)
        return bindings.occurrences_at_cursor(file.path, offset)[0].source_name

    def qualified_in(self, qualifier: str, name: str) -> str:
        return f"{qualifier}.{name}" if qualifier else name

    def _enclosing_definitions(
        self, path: str, offset: int
    ) -> list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]:
        source = self.workspace.file(path)
        definitions: list[Any] = []
        node: ast.AST = source.tree
        while True:
            for child in ast.iter_child_nodes(node):
                if _contains(source, child, offset):
                    node = child
                    if isinstance(
                        child,
                        (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
                    ):
                        definitions.append(child)
                    break
            else:
                return definitions


def _contains(source: Any, node: ast.AST, offset: int) -> bool:
    if not hasattr(node, "end_lineno") or node.end_lineno is None:
        return False
    start = source.offset_of_ast_position(node.lineno, node.col_offset)
    end = source.offset_of_ast_position(node.end_lineno, node.end_col_offset)
    return start <= offset < end


def _qualified_rename(names: _Names) -> str:
    qualifier = names.qualifier_of_symbol()
    old = names.qualified_in(qualifier, names.symbol_spelling())
    new = names.qualified_in(qualifier, names.request.new_name)
    return f"Rename `{old}` -> `{new}`"


_SUBJECTS: dict[str, Callable[[_Names], str]] = {
    "rename": _qualified_rename,
    "move-to-module-level": lambda n: f"Move `{n.symbol()}` to Module Level",
    "inline-variable": lambda n: f"Inline Variable {n.local_in_its_scope()}",
    "split-variable": lambda n: (
        f"Split Variable `{n.request.new_name}` from `{n.symbol()}`"
    ),
    "convert-to-instance-method": lambda n: (
        f"Make Instance `{n.symbol()}` on `{n.request.receiver}`"
    ),
    "remove-dead-assignment": lambda n: (
        f"Remove Dead Assignment {n.local_in_its_scope()}"
    ),
    "return-from-each-branch": lambda n: f"Return from Each Branch{n.in_enclosing()}",
    "replace-parameter-with-value": lambda n: (
        f"Replace Parameter `{n.symbol_spelling()}` of "
        f"`{n.qualifier_of_symbol()}` with Value"
    ),
    "introduce-parameter": lambda n: (
        f"Introduce Parameter `{n.request.new_name}` of `{n.enclosing()}`"
    ),
    "remove-unused-returned-value": lambda n: (
        f"Remove Unused Returned Value {n.returned_value()}"
    ),
    "reorder-parameters": lambda n: (
        f"Reorder Parameters of `{n.symbol_where_it_is_defined()}`"
    ),
    "add-override-marker": lambda n: f"Add Override Marker to `{n.symbol()}`",
    "add-type-annotation": lambda n: f"Add Type Annotation to {n.annotated()}",
    "change-type-annotation": lambda n: f"Change Type Annotations of {n.annotated()}",
    "unroll-loop": lambda n: f"Unroll Loop{n.in_enclosing()}",
    "simplify-constant-condition": lambda n: (
        f"Simplify Constant Condition{n.in_enclosing()}"
    ),
    "remove-unused-import": lambda n: f"Remove Unused Import `{n.symbol_spelling()}`",
    "introduce-guard-clause": lambda n: f"Introduce Guard Clause{n.in_enclosing()}",
    "split-and-condition": lambda n: f"Split And-Condition{n.in_enclosing()}",
    "join-nested-ifs": lambda n: f"Join Nested Ifs{n.in_enclosing()}",
    "consolidate-duplicate-conditional-fragments": lambda n: (
        f"Consolidate Duplicate Conditional Fragments{n.in_enclosing()}"
    ),
    "move-statement-into-branches": lambda n: (
        f"Move Statement into Branches{n.in_enclosing()}"
    ),
    "chain-exclusive-ifs": lambda n: f"Chain Exclusive Ifs{n.in_enclosing()}",
    "collapse-else-if": lambda n: f"Collapse Else-If{n.in_enclosing()}",
    "expand-else-if": lambda n: f"Expand Else-If{n.in_enclosing()}",
    "remove-empty-conditional": lambda n: f"Remove Empty Conditional{n.in_enclosing()}",
    "introduce-empty-conditional": lambda n: (
        f"Introduce Empty Conditional{n.in_enclosing()}"
    ),
    "replace-condition-with-known-value": lambda n: (
        f"Replace Condition with Known Value{n.in_enclosing()}"
    ),
    "replace-duplicate-function": lambda n: (
        f"Replace Duplicate `{n.symbol()}` with "
        f"`{n.qualified_in(n.qualifier_of_symbol(), n.kept_name())}`"
    ),
    "move-to-module": lambda n: f"Move `{n.symbol()}` to Module `{n.request.target}`",
    "extract-object-from-arguments": lambda n: (
        f"Extract Object `{n.request.type_name}` from Arguments of `{n.symbol()}`"
    ),
    "inline-function": lambda n: f"Inline Function `{n.symbol()}`",
    "extract-iife": lambda n: f"Extract IIFE{n.in_enclosing()}",
    "extract-method": lambda n: (
        f"Extract Method `{n.request.new_name}` from `{n.enclosing()}`"
    ),
    "extract-generator": lambda n: f"Extract Generator{n.in_enclosing()}",
    "extract-constant": lambda n: f"Extract Constant `{n.request.new_name}`",
    "extract-variable": lambda n: (
        f"Extract Variable `{n.request.new_name}`{n.in_enclosing()}"
    ),
    "change-comment": lambda n: f"Change Comment{n.in_commented()}",
    "remove-comment": lambda n: f"Remove Comment{n.in_commented()}",
    "make-method-static": lambda n: f"Make Static `{n.symbol()}`",
    "move-static-member": lambda n: (
        f"Move `{n.symbol()}` -> "
        f"`{n.qualified_in(n.request.target, n.symbol_spelling())}`"
    ),
}
