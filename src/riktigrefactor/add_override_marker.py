"""Add Override Marker: puts `@override` on a method that certainly overrides one of a base class, or on each of a class.

See docs/add-override-marker.md. What counts as overriding is in overridden_members.py, what is a marker in
override_markers.py, and the import of one in override_marker_import.py.
"""

from __future__ import annotations

import ast
import textwrap
from typing import Union

from riktigrefactor import syntax_trees
from riktigrefactor.agreed_marker import typing_certainly_has_it
from riktigrefactor.dynamic_access import AnalyzedWorkspace, uses_of_callers_scope
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.overridden_members import (
    NotKnown,
    ancestors_of,
    certainly_has,
    what_the_source_says,
    why_a_metaclass_may_answer,
)
from riktigrefactor.override_marker_import import (
    ImportNotCertainError,
    MarkerImport,
    NoMarkerToImportError,
    marker_to_import,
)
from riktigrefactor.override_markers import (
    SPELLING,
    is_a_marker,
    is_bound_on_each_path_above,
    looks_like_a_marker,
    markers_above,
    where_a_marker_may_be_read,
)
from riktigrefactor.own_scope import FUNCTIONS
from riktigrefactor.protocol import (
    AddOverrideMarkerRequest,
    Location,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    OccurrenceRole,
    Symbol,
    SymbolKind,
    analyze_workspace,
    is_dunder_name,
)
from riktigrefactor.source_statements import newline_of
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace

Method = Union[ast.FunctionDef, ast.AsyncFunctionDef]
_CONSTRUCTORS = {"__init__", "__new__"}
_OTHER_ACCESSORS_OF_A_PROPERTY = {"setter", "deleter", "getter"}
_OVERLOADS = {"typing.overload", "typing_extensions.overload"}
_MODULE_OF_A_MARKER = f"""\
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_extensions import {SPELLING} as {SPELLING}
else:

    def {SPELLING}(method):
        return method
"""


class OverrideCodes:
    """The refusal codes of Add Override Marker (see refusal-codes.md)."""

    NOT_A_METHOD = "not-a-method"
    ALREADY_MARKED = "already-marked"
    OVERRIDES_NOTHING = "overrides-nothing"
    BASE_NOT_KNOWN = "base-not-known"
    OVERRIDE_NOT_SUPPORTED = "override-not-supported"
    MARKER_NOT_AVAILABLE = "marker-not-available"
    MARKER_NOT_CERTAIN = "marker-not-certain"
    MARKER_MAY_BE_READ = "marker-may-be-read"


@experimental_refactoring
def add_override_marker(
    request: AddOverrideMarkerRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    refactoring = _AddOverrideMarker(context, request)
    edits = refactoring.edits()
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    refactoring.check_result(new_workspace)
    return Success(workspace.root_text, tuple(edits), ())


class _AddOverrideMarker:
    def __init__(
        self, context: AnalyzedWorkspace, request: AddOverrideMarkerRequest
    ) -> None:
        self.context = context
        self.file = context.file(request.file)
        target = self._target_at(self.file.offset_of_position(request.position))
        self.target = target
        self.class_node = (
            target if isinstance(target, ast.ClassDef) else self._class_around(target)
        )
        self.ancestors = ancestors_of(context, self.file, self.class_node)
        self.methods = (
            self._methods_to_mark_in_class()
            if isinstance(target, ast.ClassDef)
            else [self._checked(target)]
        )
        self._check_nothing_reads_the_marker()
        self._check_names_are_looked_up_plainly()
        self.marker_import: MarkerImport | None = None
        self.marker = self._marker()

    # ---- what gets a marker ------------------------------------------------------------------------------------

    def _target_at(self, offset: int) -> Method | ast.ClassDef:
        module = self.context.bindings.module_of_file(self.file.path)
        for occurrence in module.occurrences:
            node = occurrence.node
            if (
                occurrence.role is OccurrenceRole.DEFINITION
                and occurrence.start_offset <= offset <= occurrence.end_offset
                and (
                    isinstance(node, ast.ClassDef)
                    or (isinstance(node, FUNCTIONS) and self._is_a_method(node))
                )
            ):
                return node
        raise RefusalError(
            OverrideCodes.NOT_A_METHOD,
            "The cursor is not on the name of a method or a class where it is defined.",
            self.file.location_of_offsets(offset, offset),
        )

    def _is_a_method(self, function: Method) -> bool:
        """Its `def` binds the name in a class: not with `global` in the body of the class."""
        module = self.context.bindings.module_of_file(self.file.path)
        class_node = self._scope_around(function)
        return isinstance(class_node, ast.ClassDef) and all(
            occurrence.symbol.scope == module.existing_scope_of(class_node).path
            for occurrence in module.occurrences_of_node(function)
            if occurrence.role is OccurrenceRole.DEFINITION
        )

    def _scope_around(self, node: ast.AST) -> ast.AST:
        parent = self.context.parents.existing_parent_of(self.file, node)
        while not isinstance(parent, (*FUNCTIONS, ast.ClassDef, ast.Module)):
            parent = self.context.parents.existing_parent_of(self.file, parent)
        return parent

    def _class_around(self, method: Method) -> ast.ClassDef:
        found = self._scope_around(method)
        assert isinstance(found, ast.ClassDef)
        return found

    def _methods_to_mark_in_class(self) -> list[Method]:
        """Those that certainly override nothing, constructors, private methods, and `@overload` stay as they are."""
        found: list[Method] = []
        some_are_marked = False
        for method in self.class_node.body:
            if not (isinstance(method, FUNCTIONS) and self._is_a_method(method)):
                continue
            if self._is_marked(method):
                some_are_marked = True
            elif not (
                _is_constructor_or_private(method.name)
                or self._is_an_overload(method)
                or self._overrides(method) is False
            ):
                found.append(self._checked(method))
        if found:
            return found
        if some_are_marked:
            raise self._refusal(
                OverrideCodes.ALREADY_MARKED,
                f"Every method of {self.class_node.name} that overrides something has the marker.",
            )
        raise self._refusal(
            OverrideCodes.OVERRIDES_NOTHING,
            f"No method of {self.class_node.name} can get the marker, since none certainly overrides something.",
        )

    def _checked(self, method: Method) -> Method:
        """Refuses unless the method can have a marker, has none, and certainly overrides something."""
        if self._is_marked(method):
            raise self._refusal(
                OverrideCodes.ALREADY_MARKED, f"{method.name} has the marker.", method
            )
        why = self._why_not_supported(method)
        if why is not None:
            raise self._refusal(OverrideCodes.OVERRIDE_NOT_SUPPORTED, why, method)
        overrides = self._overrides(method)
        if isinstance(overrides, NotKnown):
            raise RefusalError(
                OverrideCodes.BASE_NOT_KNOWN,
                f"Whether {method.name} overrides something is not certain: {overrides.why}.",
                overrides.where,
            )
        if not overrides:
            raise self._refusal(
                OverrideCodes.OVERRIDES_NOTHING,
                f"No base class of {self.class_node.name} has {method.name}.",
                method,
            )
        return method

    def _overrides(self, method: Method) -> bool | NotKnown:
        return certainly_has(self.context, self.ancestors, method.name)

    def _is_marked(self, method: Method) -> bool:
        if any(
            is_a_marker(self.context, self.file, one) for one in method.decorator_list
        ):
            return True
        for one in method.decorator_list:
            if looks_like_a_marker(one):
                raise RefusalError(
                    OverrideCodes.MARKER_NOT_CERTAIN,
                    f"The decorator {self.file.text_of(one)} may or may not be a marker.",
                    self.file.location_of_node(one),
                )
        return False

    def _why_not_supported(self, method: Method) -> str | None:
        name = method.name
        if name in _CONSTRUCTORS:
            return "A constructor does not get a marker."
        if _is_constructor_or_private(name):
            return f"{name} is private to its class, and overrides nothing."
        if self._is_deleted(method):
            return f"The body of {self.class_node.name} deletes {name} again."
        if self._is_an_overload(method):
            return "Only the implementation gets a marker, and not a declaration with @overload."
        if any(
            isinstance(decorator, ast.Attribute)
            and decorator.attr in _OTHER_ACCESSORS_OF_A_PROPERTY
            for other in self.class_node.body
            if isinstance(other, FUNCTIONS) and other.name == name
            for decorator in [*other.decorator_list, *method.decorator_list]
        ):
            return f"{name} is a property with a setter or a deleter, for which no place of a marker suits every type checker."
        return None

    def _is_deleted(self, method: Method) -> bool:
        module = self.context.bindings.module_of_file(self.file.path)
        return any(
            one.role is OccurrenceRole.DELETE
            for definition in module.occurrences_of_node(method)
            for one in self.context.bindings.occurrences_of(definition.symbol)
        )

    def _is_an_overload(self, method: Method) -> bool:
        for decorator in method.decorator_list:
            symbol = what_the_source_says(self.context, self.file, decorator)
            if (
                symbol is not None
                and f"{symbol.module}.{symbol.name}" in _OVERLOADS
                and symbol.kind is SymbolKind.EXTERNAL
            ):
                return True
        return False

    def _refusal(
        self, code: str, message: str, node: ast.AST | None = None
    ) -> RefusalError:
        where = self.file.location_of_node(node or self.class_node)
        return RefusalError(code, message, where)

    # ---- what the marker is ------------------------------------------------------------------------------------

    def _check_nothing_reads_the_marker(self) -> None:
        where = where_a_marker_may_be_read(self.context)
        if where is not None:
            raise RefusalError(
                OverrideCodes.MARKER_MAY_BE_READ,
                "This may read the attribute that the marker sets on a method.",
                where,
            )

    def _check_names_are_looked_up_plainly(self) -> None:
        why = why_a_metaclass_may_answer(
            self.context, self.file, self.class_node, self.ancestors
        )
        if why is not None:
            raise self._not_certain(
                f"a name in the body of {self.class_node.name} may mean something else, since {why.why}",
                why.where,
            )
        body = [id(node) for node in self._own_nodes_of_the_class()]
        for name, use in uses_of_callers_scope(self.context):
            if id(use.node) in body and name != "super":
                raise self._not_certain(
                    f"{use.description} may bind names in the body of {self.class_node.name}",
                    use.location,
                )

    def _own_nodes_of_the_class(self) -> list[ast.AST]:
        found: list[ast.AST] = []
        pending: list[ast.AST] = list(self.class_node.body)
        while pending:
            node = pending.pop()
            found.append(node)
            if isinstance(node, FUNCTIONS):
                pending += node.decorator_list
            elif not isinstance(node, (ast.Lambda, ast.ClassDef)):
                pending += ast.iter_child_nodes(node)
        return found

    def _marker(self) -> str:
        """How the code of the class writes it."""
        statement = self._statement_of_the_module()
        shadowed = None
        typing_has_it = typing_certainly_has_it(self.context, self.file)
        for marker in markers_above(self.context, self.file, statement, typing_has_it):
            shadowed = self._where_it_means_something_else(marker)
            if shadowed is None:
                return marker
        if shadowed is not None:
            raise self._not_certain(
                "something around the method binds the name of the marker", shadowed
            )
        names = self.context.bindings.module_of_file(self.file.path).module_level_names
        if SPELLING in names:
            raise self._not_certain(
                f"{SPELLING} in {self.file.path} is not certainly a marker, or not certainly bound above the class"
            )
        try:
            source = marker_to_import(self.context, self.file)
            self.marker_import = MarkerImport(self.context, self.file, source)
        except NoMarkerToImportError as error:
            raise self._not_available(str(error)) from None
        except ImportNotCertainError as error:
            raise self._not_certain(str(error), error.where) from None
        return source.bound_name

    def _not_available(self, why_not_as_in_other_files: str) -> RefusalError:
        package = (self.file.module_name or "").rpartition(".")[0].partition(".")[0]
        module = f"{package}._override" if package else "_override"
        return RefusalError(
            OverrideCodes.MARKER_NOT_AVAILABLE,
            f"{self.file.path} has no marker above the class, not every Python that the project accepts certainly has typing.override, "
            "the project does not declare that it always needs typing_extensions 4.4 or later, and "
            f"{why_not_as_in_other_files}.",
            self.file.location_of_node(self.class_node),
            f"Add `from {module} import {SPELLING}` to the file. From then on, the tool adds the same import to the other "
            "files where it certainly works, as long as every file that imports a marker has the same one. Where the "
            f"project has no module with a marker yet, add {module}, once:\n"
            f"{textwrap.indent(_MODULE_OF_A_MARKER, '    ')}",
        )

    def _statement_of_the_module(self) -> ast.stmt:
        node: ast.AST = self.class_node
        while node not in self.file.tree.body:
            node = self.context.parents.existing_parent_of(self.file, node)
        assert isinstance(node, ast.stmt)
        return node

    def _where_it_means_something_else(self, marker: str) -> Location | None:
        """Where a class or function around the methods binds the name that the marker starts with."""
        name = marker.partition(".")[0]
        module = self.context.bindings.module_of_file(self.file.path)
        scope = module.existing_scope_of(self.class_node)
        around = [scope, *scope.enclosing_scopes()]
        paths = {one.path for one in around if one.path}
        for occurrence in module.occurrences:
            if occurrence.symbol.name == name and occurrence.symbol.scope in paths:
                return self.file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                )
        return None

    def _not_certain(self, why: str, where: Location | None = None) -> RefusalError:
        return RefusalError(
            OverrideCodes.MARKER_NOT_CERTAIN,
            f"The marker is not certain: {why}.",
            where or self.file.location_of_node(self.class_node),
        )

    # ---- the change --------------------------------------------------------------------------------------------

    def edits(self) -> list[TextEdit]:
        edits = [self._edit_above(method) for method in self.methods]
        if self.marker_import is not None:
            edits.append(self._edit_of_the_import(self.marker_import))
        return sorted(edits, key=lambda edit: edit.start)

    def _edit_of_the_import(self, marker_import: MarkerImport) -> TextEdit:
        try:
            return marker_import.edit()
        except ImportNotCertainError as error:
            raise self._not_certain(str(error), error.where) from None

    def _edit_above(self, method: Method) -> TextEdit:
        file = self.file
        start = file.start_offset(method)
        first = file.position_of_offset(start).line
        while first > 1 and self._text_of_line(first - 1).strip(" \t\f") == "\\":
            first -= 1  # joined lines have the indentation of the first
        first_line = self._text_of_line(first)
        indentation = first_line[: len(first_line) - len(first_line.lstrip(" \t\f"))]
        text = f"@{self.marker}{newline_of(file.text)}{indentation}"
        return self.context.workspace.edit(file.path, start, start, text)

    def _text_of_line(self, line: int) -> str:
        start = self.file.line_start_offset(line)
        return self.file.text[start : self.file.line_text_end_offset(line)]

    # ---- the result --------------------------------------------------------------------------------------------

    def check_result(self, new_workspace: Workspace) -> None:
        new_file = new_workspace.file(self.file.path)
        copies = MatchingNodes()
        expected = copies.add_copy_of(self.file.tree)
        for method in self.methods:
            decorator = syntax_trees.parse(self.marker, mode="eval").body
            copies.of(method).decorator_list.append(decorator)
        if self.marker_import is not None:
            added = syntax_trees.parse(self.marker_import.text).body
            expected.body[self.marker_import.index : self.marker_import.index] = added
        if syntax_trees.dump(expected) != syntax_trees.dump(new_file.tree):
            raise RefusalError(
                RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                f"{self.file.path} changed in a way other than adding the marker and its import.",
            )
        new_context = AnalyzedWorkspace(new_workspace, analyze_workspace(new_workspace))
        new_nodes = MatchingNodes()
        new_nodes.add(expected, new_file.tree)
        for method in self.methods:
            new_method = new_nodes.of(copies.of(method))
            self._check_means_the_marker(new_context, new_file, new_method)

    def _check_means_the_marker(
        self, context: AnalyzedWorkspace, file: SourceFile, method: Method
    ) -> None:
        decorator = method.decorator_list[-1]
        name = decorator.value if isinstance(decorator, ast.Attribute) else decorator
        [occurrence] = context.bindings.module_of_file(file.path).occurrences_of_node(
            name
        )
        statement: ast.AST = method
        while statement not in file.tree.body:
            statement = context.parents.existing_parent_of(file, statement)
        assert isinstance(statement, ast.stmt)
        symbol = Symbol(SymbolKind.BINDING, file.module_key, (), occurrence.symbol.name)
        if (
            occurrence.symbol != symbol
            or occurrence.alternatives
            or not is_a_marker(context, file, decorator)
            or not is_bound_on_each_path_above(context, symbol, statement)
        ):
            raise self._not_certain(
                f"{self.marker} may mean something else above {method.name}"
            )


def _is_constructor_or_private(name: str) -> bool:
    return name in _CONSTRUCTORS or (name.startswith("__") and not is_dunder_name(name))


DESCRIPTOR = RefactoringDescriptor(
    name="add-override-marker",
    help="put @override on a method that certainly overrides one of a base class, or on each such method of a class",
    location_kind=AtCursor(),
    request_class=AddOverrideMarkerRequest,
    run=add_override_marker,
)
