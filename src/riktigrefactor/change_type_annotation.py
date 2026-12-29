"""Change Type Annotation: gives a parameter, a returned value, a variable, or an attribute another type than it has.

See docs/change-type-annotation.md, and annotation_writing.py for the checks of the new type. This module proves that
nothing misses the old one.
"""

from __future__ import annotations

import argparse
import ast
from collections.abc import Iterator

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.annotation_readers import AnnotationReaders
from riktigrefactor.annotation_writing import (
    THE_TYPE_IS_NOT_CHECKED,
    Annotated,
    Annotation,
    AnnotationCodes,
    CheckOfNames,
    WritingAnnotations,
    request_from_command_line,
    request_from_options,
    write_annotations,
)
from riktigrefactor.lost_comments import comments_with_offsets
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.own_scope import FUNCTIONS
from riktigrefactor.protocol import (
    AnnotationRequest,
    ChangeTypeAnnotationRequest,
    Location,
    RefusalError,
    Result,
    TextEdit,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import (
    AtCursor,
    RefactoringDescriptor,
    UsageError,
)
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.workspace import Workspace


class ChangeTypeAnnotationCodes:
    """The refusal codes that Add Type Annotation does not have (see refusal-codes.md)."""

    NOT_ANNOTATED = "not-annotated"
    TYPE_NOT_CHANGED = "type-not-changed"
    COMMENT_IN_THE_TYPE = "comment-in-the-type"
    OLD_TYPE_NOT_CERTAIN = "old-type-not-certain"


_Codes = ChangeTypeAnnotationCodes
_CHANGES_THE_FUNCTION_AROUND_IT = (
    newer_syntax.NamedExpr,
    ast.Yield,
    ast.YieldFrom,
    ast.Await,
)
_NAMES_THAT_KEEP_THE_CLASS = {"super", "__class__"}
"""A function that mentions one of them gets a variable with the class around it, also when it is never evaluated."""


@experimental_refactoring
def change_type_annotation(
    request: ChangeTypeAnnotationRequest, workspace: Workspace
) -> Result:
    return write_annotations(_Changing, request, workspace)


class _Changing:
    def __init__(self, writing: WritingAnnotations) -> None:
        self.writing = writing
        self.context = writing.context
        self.file = writing.file

    def assignment_to(self, node: ast.AST) -> ast.AnnAssign | None:
        parent = self.context.parents.of(self.file, node)
        while isinstance(parent, ast.Attribute):
            node, parent = parent, self.context.parents.of(self.file, parent)
        if isinstance(parent, ast.AnnAssign) and parent.target is node:
            return parent
        if isinstance(parent, ast.Assign) and parent.targets == [node]:
            raise self._not_annotated(parent)
        return None

    def wanted_annotations(
        self, request: AnnotationRequest
    ) -> Iterator[tuple[Annotated, str]]:
        if request.types:
            yield from self.writing.wanted_annotations_by_name(request)
        elif request.type is not None:
            yield self.writing.target, request.type
        else:
            raise RefusalError(
                AnnotationCodes.TYPE_NOT_CERTAIN,
                "No type is given.",
                self.writing.location(self.writing.target),
                f"Give the type. {THE_TYPE_IS_NOT_CHECKED}",
            )

    # ---- whether it has one that can change ----------------------------------------------------------------------

    def check_can_be_annotated(self, node: Annotated) -> None:
        if isinstance(node, ast.AnnAssign):
            self._check_nothing_reads_variable(node)
            return
        function: ast.AST | None = node
        while isinstance(function, (ast.arg, ast.arguments)):
            function = self.context.parents.of(self.file, function)
        if not isinstance(function, FUNCTIONS):
            raise self._not_annotatable(
                node, "A parameter of a lambda has no place for a type."
            )
        if _old_type(node) is None:
            raise self._not_annotated(node)
        self.writing.check_nothing_reads_function(function)

    def _check_nothing_reads_variable(self, statement: ast.AnnAssign) -> None:
        holder = self.writing.scope_around(statement)
        if isinstance(holder, FUNCTIONS):
            return
        target = statement.target
        if isinstance(target, ast.Name) and not statement.simple:
            raise self._not_annotatable(
                target, "Outside a function, a name in parentheses is not supported."
            )
        if isinstance(holder, ast.ClassDef) and isinstance(target, ast.Name):
            found = AnnotationReaders(self.context).why_variable_of_class_may_be_read(
                self.file, holder, target.id
            )
            if found is not None:
                raise RefusalError(
                    AnnotationCodes.ANNOTATIONS_MAY_BE_READ,
                    f"{found.what} may read the type of {target.id} in {holder.name}, as @dataclass does.",
                    found.where,
                )
            return
        why = self.writing.why_not_outside_a_function(holder, target)
        if why is not None:
            raise self._not_annotatable(target, why)

    def _not_annotatable(self, node: ast.AST, why: str) -> RefusalError:
        return RefusalError(
            AnnotationCodes.NOT_ANNOTATABLE, why, self.writing.location(node)
        )

    def _not_annotated(self, node: ast.AST) -> RefusalError:
        what = "It"
        if isinstance(node, FUNCTIONS):
            what = "What the function returns"
        elif isinstance(node, ast.arg):
            what = f"The parameter {node.arg}"
        return RefusalError(
            _Codes.NOT_ANNOTATED,
            f"{what} has no type yet.",
            self.writing.location(node),
            "Use Add Type Annotation instead.",
        )

    # ---- the change --------------------------------------------------------------------------------------------

    def edit_of(self, annotation: Annotation) -> TextEdit:
        old = _old_type(annotation.node)
        assert old is not None
        self._check_old_type(annotation, old)
        file = self.file
        return self.writing.edit(
            file.start_offset(old), file.end_offset(old), annotation.text
        )

    def put_in(self, copies: MatchingNodes, annotation: Annotation) -> None:
        self.writing.put_in(copies, annotation)

    def _check_old_type(self, annotation: Annotation, old: ast.expr) -> None:
        file = self.file
        if syntax_trees.dump(old) == syntax_trees.dump(annotation.type):
            raise RefusalError(
                _Codes.TYPE_NOT_CHANGED,
                f"{annotation.text} is the type that it has.",
                self.writing.location(old),
            )
        start, end = file.start_offset(old), file.end_offset(old)
        for offset, comment in comments_with_offsets(file):
            if start <= offset < end:
                raise RefusalError(
                    _Codes.COMMENT_IN_THE_TYPE,
                    "There is a comment inside the old type, which would be lost.",
                    file.location_of_offsets(offset, offset + len(comment)),
                    "Move the comment out of the type first.",
                )
        self._check_names_of_old_type(old)
        if self.writing.is_evaluated(annotation.node):
            self._check_old_type_was_evaluated_without_effect(annotation, old)

    def _check_names_of_old_type(self, old: ast.expr) -> None:
        for node in ast.walk(old):
            if isinstance(node, _CHANGES_THE_FUNCTION_AROUND_IT):
                raise self._old_type_not_certain(
                    f"{self.file.text_of(node)} can change the function around it",
                    self.writing.location(node),
                )
            if isinstance(node, ast.Name) and not self._is_of_the_module(node):
                raise self._old_type_not_certain(
                    f"{node.id} is not certainly a name of the module or a builtin there, and a function or a class around "
                    "it may keep the variable only because the type names it",
                    self.writing.location(node),
                )

    def _is_of_the_module(self, name: ast.Name) -> bool:
        occurrences = self.writing.module.occurrences_of_node(name)
        return (
            len(occurrences) == 1
            and name.id not in _NAMES_THAT_KEEP_THE_CLASS
            and all(
                _is_global_or_builtin(symbol)
                for symbol in (occurrences[0].symbol, *occurrences[0].alternatives)
            )
        )

    def _check_old_type_was_evaluated_without_effect(
        self, annotation: Annotation, old: ast.expr
    ) -> None:
        if isinstance(old, ast.Constant):
            return
        text = self.file.text_of(old)
        check = CheckOfNames(
            self.context,
            self.file,
            self.writing,
            Annotation(annotation.node, text, old),
        )
        try:
            check.check_syntax(old)
            check.check_names(old)
            check.check_evaluation(old)
        except RefusalError as refusal:
            raise self._old_type_not_certain(
                "Python evaluates it, and it is not certain that this has no effect and does not fail: "
                + refusal.message.rstrip("."),
                self.writing.location(old),
            ) from refusal

    def _old_type_not_certain(self, why: str, where: Location) -> RefusalError:
        return RefusalError(
            _Codes.OLD_TYPE_NOT_CERTAIN,
            f"The old type cannot go without a change in behavior for certain: {why}.",
            where,
        )


def _old_type(node: Annotated) -> ast.expr | None:
    if isinstance(node, (ast.arg, ast.AnnAssign)):
        return node.annotation
    return node.returns if isinstance(node, FUNCTIONS) else None


def _is_global_or_builtin(symbol: Symbol) -> bool:
    """A name that nothing binds is looked up among the globals and builtins too."""
    return symbol.is_module_global or symbol.kind is not SymbolKind.BINDING


def _request_from_options(
    location: Location, options: dict[str, object]
) -> ChangeTypeAnnotationRequest:
    request = request_from_options(ChangeTypeAnnotationRequest, location, options)
    if request.type is None and not request.types:
        raise ValueError('the option "type" or "types" is required.')
    return request


def _request_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> ChangeTypeAnnotationRequest:
    if not arguments.type:
        raise UsageError("Give the new type with --type.")
    return request_from_command_line(ChangeTypeAnnotationRequest, location, arguments)


def _add_command_line_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--type",
        action="append",
        default=[],
        metavar="TYPE",  # one with brackets makes `--help` fail on Python 3.5
        help="the new type of what the cursor is on; or, on the name of a function, NAME=TYPE for each parameter, "
        "and return=TYPE; may be repeated",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="change-type-annotation",
    help="give a parameter, a returned value, a variable, or an attribute another type than it has, where that changes nothing",
    location_kind=AtCursor(),
    request_class=ChangeTypeAnnotationRequest,
    run=change_type_annotation,
    request_from_options=_request_from_options,
    add_command_line_options=_add_command_line_options,
    request_from_command_line=_request_from_command_line,
)
