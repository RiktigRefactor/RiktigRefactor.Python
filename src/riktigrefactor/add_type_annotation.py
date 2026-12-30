"""Add Type Annotation: writes down the type of a parameter, a returned value, a variable, or an attribute.

See docs/add-type-annotation.md, and annotation_writing.py for what it shares with Change Type Annotation.
"""

from __future__ import annotations

import argparse
import ast
from collections.abc import Iterator

from riktigrefactor.annotation_readers import FunctionNode
from riktigrefactor.annotation_writing import (
    THE_TYPE_IS_NOT_CHECKED,
    Annotated,
    Annotation,
    AnnotationCodes,
    WritingAnnotations,
    add_command_line_options_of_both,
    request_from_command_line,
    request_from_options,
    write_annotations,
)
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.own_scope import FUNCTIONS, nodes_of_the_scope
from riktigrefactor.protocol import (
    AddTypeAnnotationRequest,
    AnnotationRequest,
    RefusalError,
    Result,
    TextEdit,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.reordered_lists import significant_characters
from riktigrefactor.semantics import OccurrenceRole
from riktigrefactor.workspace import SourceFile, Workspace


@experimental_refactoring
def add_type_annotation(
    request: AddTypeAnnotationRequest, workspace: Workspace
) -> Result:
    return write_annotations(_Adding, request, workspace)


class _Adding:
    def __init__(self, writing: WritingAnnotations) -> None:
        self.writing = writing
        self.context = writing.context
        self.file = writing.file
        self.module = writing.module

    def assignment_to(self, node: ast.AST) -> ast.Assign | None:
        parent = self.context.parents.of(self.file, node)
        while isinstance(parent, ast.Attribute):
            node, parent = parent, self.context.parents.of(self.file, parent)
        if isinstance(parent, ast.AnnAssign) and parent.target is node:
            raise self._already_annotated(parent)
        if isinstance(parent, ast.Assign) and parent.targets == [node]:
            return parent
        return None

    def _already_annotated(self, node: ast.AST) -> RefusalError:
        return RefusalError(
            AnnotationCodes.ALREADY_ANNOTATED,
            "It has an annotation already.",
            self.writing.location(node),
        )

    def wanted_annotations(
        self, request: AnnotationRequest
    ) -> Iterator[tuple[Annotated, str]]:
        if request.types:
            yield from self.writing.wanted_annotations_by_name(request)
        elif request.type is not None:
            yield self.writing.target, request.type
        else:
            self._check_returns_nothing()
            yield self.writing.target, "None"

    def _check_returns_nothing(self) -> None:
        """Without a type, only `-> None` is added, where the code alone says so."""
        target = self.writing.target
        why = None
        if not isinstance(target, FUNCTIONS):
            why = "only what a function returns can be certain from the code"
        else:
            own = list(nodes_of_the_scope(target.body))
            returns = [node for node in own if isinstance(node, ast.Return)]
            if any(isinstance(node, (ast.Yield, ast.YieldFrom)) for node in own):
                why = "the function is a generator"
            elif not all(
                node.value is None
                or (isinstance(node.value, ast.Constant) and node.value.value is None)
                for node in returns
            ):
                why = "the function returns a value"
            elif all(_does_nothing(statement) for statement in target.body) or (
                not returns and _may_never_end(target.body[-1])
            ):
                why = "the function may be a placeholder, or never return"
        if why is not None:
            raise RefusalError(
                AnnotationCodes.TYPE_NOT_CERTAIN,
                f"No type is given, and {why}.",
                self.writing.location(target),
                f"Give the type. {THE_TYPE_IS_NOT_CHECKED}",
            )

    # ---- whether it can have one -------------------------------------------------------------------------------

    def check_can_be_annotated(self, node: Annotated) -> None:
        if isinstance(node, ast.arg):
            function = self.context.parents.of(self.file, node)
            while isinstance(function, ast.arguments):
                function = self.context.parents.of(self.file, function)
            if not isinstance(function, FUNCTIONS):
                raise RefusalError(
                    AnnotationCodes.NOT_ANNOTATABLE,
                    "A parameter of a lambda has no place for a type.",
                    self.writing.location(node),
                )
            if node.annotation is not None:
                raise self._already_annotated(node)
            self.writing.check_nothing_reads_function(function)
        elif isinstance(node, ast.Assign):
            self._check_assignment(node)
        elif isinstance(node, FUNCTIONS):
            if node.returns is not None:
                raise self._already_annotated(node)
            self.writing.check_nothing_reads_function(node)

    def _check_assignment(self, statement: ast.Assign) -> None:
        file, target = self.file, statement.targets[0]
        after = next(
            significant_characters(
                file.text, file.end_offset(target), file.start_offset(statement.value)
            )
        )
        python = self.context.workspace.target
        why = None
        if (
            not isinstance(target, (ast.Name, ast.Attribute))
            or file.start_offset(statement) != file.start_offset(target)
            or file.text[after] != "="
        ):
            why = "Only a name or an attribute without parentheses can get a type in an assignment."
        elif not python.has_annotated_variables:
            why = "Before Python 3.6, a variable or attribute cannot have a type."
        elif python.needs_parentheses_around_annotated_values and _needs_parentheses(
            file, statement.value
        ):
            why = "Before Python 3.8, the value has to be in parentheses when the variable has a type."
        holder = self.writing.scope_around(statement)
        if why is None and not isinstance(holder, FUNCTIONS):
            why = self.writing.why_not_outside_a_function(holder, target)
        if why is None and isinstance(target, ast.Name):
            scope = self.module.scope_of(holder)
            [occurrence] = self.module.occurrences_of_node(target)
            if scope is None or occurrence.symbol.scope != scope.path:
                why = f"{target.id} is a variable of another scope there, and Python does not accept a type for it."
            elif any(
                isinstance(node, (ast.Global, ast.Nonlocal)) and target.id in node.names
                for node in ast.walk(holder)
            ):
                why = f"{target.id} is declared global or nonlocal, and Python does not accept a type for it."
        if why is not None:
            raise RefusalError(
                AnnotationCodes.NOT_ANNOTATABLE, why, self.writing.location(target)
            )

    def edit_of(self, annotation: Annotation) -> TextEdit:
        file, node = self.file, annotation.node
        if isinstance(node, FUNCTIONS):
            end = self._end_of_the_parameters(node)
            return self.writing.edit(end, end, f" -> {annotation.text}")
        end = file.end_offset(node.targets[0] if isinstance(node, ast.Assign) else node)
        text = file.text
        has_a_default_value_beside_it = (
            isinstance(node, ast.arg)
            and text[end : end + 1] == "="
            and not text[end + 1 : end + 2].isspace()
        )
        if has_a_default_value_beside_it:
            return self.writing.edit(end, end + 1, f": {annotation.text} = ")
        return self.writing.edit(end, end, f": {annotation.text}")

    def _end_of_the_parameters(self, function: FunctionNode) -> int:
        """After the parenthesis that closes them."""
        file = self.file
        inside = [
            node
            for node in [
                *ast.walk(function.args),
                *getattr(function, "type_params", ()),
            ]
            if hasattr(node, "lineno")
        ]
        [name] = [
            occurrence
            for occurrence in self.module.occurrences_of_node(function)
            if occurrence.role is OccurrenceRole.DEFINITION
        ]
        start = max([name.end_offset, *(file.end_offset(node) for node in inside)])
        characters = list(
            significant_characters(
                file.text, start, file.start_offset(function.body[0])
            )
        )
        return next(
            position + 1
            for position, following in zip(characters, characters[1:])
            if file.text[position] == ")" and file.text[following] == ":"
        )

    def put_in(self, copies: MatchingNodes, annotation: Annotation) -> None:
        node = copies.of(annotation.node)
        if not isinstance(node, ast.Assign):
            self.writing.put_in(copies, annotation)
            return
        [target] = node.targets
        assert isinstance(target, (ast.Name, ast.Attribute))
        is_name = int(isinstance(target, ast.Name))
        holder = self.context.parents.existing_parent_of(self.file, annotation.node)
        _replace(
            copies.of(holder),
            node,
            ast.AnnAssign(target, annotation.type, node.value, is_name),
        )


def _does_nothing(statement: ast.stmt) -> bool:
    return isinstance(statement, (ast.Pass, ast.Raise)) or (
        isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)
    )


def _may_never_end(statement: ast.stmt) -> bool:
    return isinstance(statement, ast.Raise) or (
        isinstance(statement, ast.While) and isinstance(statement.test, ast.Constant)
    )


def _replace(holder: ast.AST, old: ast.stmt, new: ast.stmt) -> None:
    for _, value in ast.iter_fields(holder):
        if isinstance(value, list):
            value[:] = [new if item is old else item for item in value]


def _needs_parentheses(file: SourceFile, value: ast.expr) -> bool:
    """`a, b` and `yield`, as they are written."""
    is_open = isinstance(value, ast.Tuple) and not file.text_of(value).startswith("(")
    return is_open or isinstance(value, (ast.Yield, ast.YieldFrom))


def _add_command_line_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--type",
        action="append",
        default=[],
        metavar="TYPE",  # one with brackets makes `--help` fail on Python 3.5
        help="the type of what the cursor is on; or, on the name of a function, NAME=TYPE for each parameter, "
        "and return=TYPE; may be repeated. Without it, a function that returns nothing gets -> None",
    )
    add_command_line_options_of_both(command)


DESCRIPTOR = RefactoringDescriptor(
    name="add-type-annotation",
    help="add the type you give to a parameter, a returned value, a variable, or an attribute, where that changes nothing",
    location_kind=AtCursor(),
    request_class=AddTypeAnnotationRequest,
    run=add_type_annotation,
    request_from_options=lambda location, options: request_from_options(
        AddTypeAnnotationRequest, location, options
    ),
    add_command_line_options=_add_command_line_options,
    request_from_command_line=lambda location, arguments: request_from_command_line(
        AddTypeAnnotationRequest, location, arguments
    ),
)
