"""Move static member: moves a `@staticmethod` or a literal class attribute from one closed class to another.

See docs/move-static-member.md. Both classes are at the top level of the same file, the target before the source, and
every use of the member is `Source.name`, which becomes `Target.name`.
"""

import argparse
import ast
import copy
import io
import re
import unicodedata

from riktigrefactor.closed_classes import symbol_of_class, why_class_definition_is_not_closed
from riktigrefactor.convert_to_instance_method import check_dynamic_access
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.make_method_static import check_staticmethod_is_the_builtin
from riktigrefactor.protocol import (
    Location,
    MoveStaticMemberRequest,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor, required_name
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import OccurrenceRole, ScopeKind, Symbol, SymbolKind, analyze_workspace
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    statement_fills_its_lines,
    statement_start,
    string_continuation_lines,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace

_STRING_WITH_SOURCE_TEXT_NODES = tuple(getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name))
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_UNSUPPORTED_BOOLEAN_OPTIONS = ("widenAccessibility", "createTarget", "allowImportChanges")


class MoveStaticMemberCodes:
    """The refusal codes of Move static member (see refusal-codes.md)."""

    NOT_A_STATIC_MEMBER = "not-a-static-member"
    TARGET_NOT_USABLE = "target-not-usable"
    MEMBER_NAME_TAKEN = "member-name-taken"
    REFERENCE_NOT_MOVABLE = "reference-not-movable"
    MEMBER_NOT_MOVABLE = "member-not-movable"
    CLASS_NOT_CLOSED = "class-not-closed"


def _refuse(code: str, message: str, location: Location | None = None, suggestion: str | None = None) -> RefusalError:
    return RefusalError(code, message, location, suggestion)


@returning_refusals
def move_static_member(request: MoveStaticMemberRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    member, source_class = _member_at(context, file, file.offset_of_position(request.position))
    location = file.location_of_node(member)
    name = _member_name(member)
    member_symbol = _symbol_of_member(context, file, member, name)
    _check_member_can_move(context, file, member, name, member_symbol, source_class, location)
    target_class = _target_class(file, request.target, source_class, location)
    for class_node in (source_class, target_class):
        why = why_class_definition_is_not_closed(context, file, class_node)
        if why is not None:
            raise _refuse(
                MoveStaticMemberCodes.CLASS_NOT_CLOSED,
                f"{class_node.name} {why}, so a subclass or another object might change which {name} is found.",
                file.location_of_node(class_node),
            )
    check_staticmethod_is_the_builtin(context, file, target_class, location)
    if file.tree.body.index(target_class) > file.tree.body.index(source_class):
        raise _refuse(
            MoveStaticMemberCodes.TARGET_NOT_USABLE,
            f"{target_class.name} is defined after {source_class.name}, so a use of the member could run before the "
            "target exists.",
            location,
        )
    _check_name_is_free(context, name, source_class, location)
    references = _references(context, file, name, source_class, target_class)
    check_dynamic_access(context, member_symbol, name)

    edits = [
        *_edits_moving_the_member(workspace, file, member, source_class, target_class, location),
        *(workspace.edit(file.path, file.start_offset(r), file.end_offset(r), target_class.name) for r in references),
    ]
    edits.sort(key=lambda edit: (edit.start.line, edit.start.column))
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _verify_new_tree(new_workspace.file(file.path), file, member, source_class, target_class, references)
    return Success(workspace.root_text, tuple(edits), ())


def _member_name(member: ast.stmt) -> str:
    if isinstance(member, ast.Assign):
        return member.targets[0].id
    return member.name


def _member_at(context: AnalyzedWorkspace, file: SourceFile, offset: int) -> tuple[ast.stmt, ast.ClassDef]:
    at_cursor = context.bindings.occurrences_at_cursor(file.path, offset)
    if not at_cursor:
        raise _refuse(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    cursor = at_cursor[0]
    not_a_member = _refuse(
        MoveStaticMemberCodes.NOT_A_STATIC_MEMBER,
        "The cursor is not on a @staticmethod, a class attribute assigned once with =, or a use of one as "
        "Class.name, in a class at the top level of this file.",
    )
    if cursor.file != file.path:
        raise not_a_member
    node = cursor.node
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        class_node = _class_named_by(context, file, node.value)
        if class_node is None:
            raise not_a_member
        statements = [s for s in class_node.body if _is_member_named(s, node.attr)]
        if len(statements) != 1:
            raise not_a_member
        return statements[0], class_node
    statement = node
    if isinstance(node, ast.Name):
        statement = context.parents.of(file, node)
    parent = context.parents.of(file, statement)
    if isinstance(parent, ast.ClassDef) and statement in parent.body and parent in file.tree.body:
        if _is_member_named(statement, _member_name_or_none(statement)):
            return statement, parent
    raise not_a_member


def _member_name_or_none(statement: ast.AST) -> str | None:
    if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
        return statement.targets[0].id
    if isinstance(statement, _FUNCTION_NODES):
        return statement.name
    return None


def _is_member_named(statement: ast.AST, name: str | None) -> bool:
    return name is not None and _member_name_or_none(statement) == name


def _class_named_by(context: AnalyzedWorkspace, file: SourceFile, name: ast.Name) -> ast.ClassDef | None:
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(name)
    if len(occurrences) != 1:
        return None
    origin = context.bindings.origin_of(occurrences[0].symbol)
    definitions = context.bindings.binding_occurrences_of(origin)
    if len(definitions) == 1 and isinstance(definitions[0].node, ast.ClassDef) and definitions[0].node in file.tree.body:
        return definitions[0].node
    return None


def _symbol_of_member(context: AnalyzedWorkspace, file: SourceFile, member: ast.stmt, name: str) -> Symbol:
    module = context.bindings.module_of_file(file.path)
    node = member
    if isinstance(member, ast.Assign):
        node = member.targets[0]
    bindings = [o for o in module.occurrences_of_node(node) if o.role is not OccurrenceRole.READ]
    return bindings[0].symbol


def _is_literal(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return all(_is_literal(element) for element in node.elts)
    if isinstance(node, ast.Dict):
        return all(key is not None and _is_literal(key) for key in node.keys) and all(_is_literal(v) for v in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return isinstance(node.operand, ast.Constant)
    return False


def _check_member_can_move(
    context: AnalyzedWorkspace,
    file: SourceFile,
    member: ast.stmt,
    name: str,
    member_symbol: Symbol,
    source_class: ast.ClassDef,
    location: Location,
) -> None:
    def refuse(code: str, why: str, where: Location = location) -> RefusalError:
        return _refuse(code, f"{name} {why}.", where)

    if name.startswith("__"):
        raise refuse(MoveStaticMemberCodes.MEMBER_NOT_MOVABLE, "has a private or special name, which Python mangles or looks up by spelling")
    if sum(1 for s in source_class.body if _is_member_named(s, name)) != 1 or len(
        context.bindings.binding_occurrences_of(member_symbol)
    ) != 1:
        raise refuse(MoveStaticMemberCodes.NOT_A_STATIC_MEMBER, "is not bound exactly once in the class")
    if any(o.role not in (OccurrenceRole.DEFINITION, OccurrenceRole.WRITE) for o in context.bindings.occurrences_of(member_symbol)) and (
        len(context.bindings.occurrences_of(member_symbol)) != 1
    ):
        raise refuse(MoveStaticMemberCodes.REFERENCE_NOT_MOVABLE, "is used by its bare name in the class body")
    if not statement_fills_its_lines(file, member):
        raise _refuse(RefusalCodes.INVALID_SELECTION, "The member does not fill its own lines.", location)
    if len(source_class.body) == 1:
        raise refuse(MoveStaticMemberCodes.MEMBER_NOT_MOVABLE, "is the only statement of its class, which would be left empty")
    if isinstance(member, ast.Assign):
        if len(member.targets) != 1 or not isinstance(member.targets[0], ast.Name):
            raise refuse(MoveStaticMemberCodes.NOT_A_STATIC_MEMBER, "is not a class attribute assigned once with =")
        if not _is_literal(member.value):
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "has a value that is not a literal, so moving it could change when it is evaluated or what its names mean",
            )
        return
    is_plain_static = (
        isinstance(member, _FUNCTION_NODES)
        and len(member.decorator_list) == 1
        and isinstance(member.decorator_list[0], ast.Name)
        and member.decorator_list[0].id == "staticmethod"
    )
    if not is_plain_static:
        raise refuse(
            MoveStaticMemberCodes.NOT_A_STATIC_MEMBER,
            "is not decorated with only @staticmethod; a method with no decorator takes its receiver and is not static, "
            "so use Make method static first",
        )
    arguments = member.args
    all_arguments = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg]
    defaults = [*arguments.defaults, *(d for d in arguments.kw_defaults if d is not None)]
    if (
        getattr(member, "type_params", None)
        or member.returns is not None
        or any(a is not None and a.annotation is not None for a in all_arguments)
        or not all(isinstance(default, ast.Constant) for default in defaults)
    ):
        raise refuse(
            MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
            "has an annotation, type parameter or non-constant default, which would be evaluated at another time",
        )
    for node in ast.walk(member):
        used = []
        if isinstance(node, ast.Name):
            used = [node.id]
        elif isinstance(node, ast.Attribute):
            used = [node.attr]
        elif isinstance(node, ast.Global):
            used = ["global"]
        if any(
            unicodedata.normalize("NFKC", u) in ("super", "__class__", "global")
            or (u.startswith("__") and not u.endswith("__"))
            for u in used
        ):
            raise refuse(
                MoveStaticMemberCodes.MEMBER_NOT_MOVABLE,
                "uses super, __class__, global, or a private name, which depend on the class or the class's name",
                file.location_of_node(node),
            )


def _target_class(file: SourceFile, target: str, source_class: ast.ClassDef, location: Location) -> ast.ClassDef:
    module_part, _, class_name = target.rpartition(".")

    def not_usable(why: str) -> RefusalError:
        return _refuse(MoveStaticMemberCodes.TARGET_NOT_USABLE, f"The target {target} {why}.", location)

    if module_part and module_part != file.module_name:
        raise not_usable("is not in this file; moving between files is not supported")
    classes = [s for s in file.tree.body if isinstance(s, ast.ClassDef) and s.name == class_name]
    if len(classes) != 1:
        raise not_usable("is not a class defined once at the top level of this file")
    if classes[0] is source_class:
        raise not_usable("is the class the member is already in")
    return classes[0]


def _check_name_is_free(context: AnalyzedWorkspace, name: str, source_class: ast.ClassDef, location: Location) -> None:
    for module in context.bindings.modules.values():
        for scope in module.scopes:
            if scope.kind is ScopeKind.CLASS and scope.node is not source_class and name in scope.bound_names:
                raise _refuse(
                    MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                    f"A class body binds {name}, which the moved member could hide or be hidden by.",
                    module.file.location_of_node(scope.node),
                )
    for path, file in context.workspace.files.items():
        for node in ast.walk(file.tree):
            if isinstance(node, ast.MatchClass) and name in node.kwd_attrs:
                raise _refuse(
                    MoveStaticMemberCodes.MEMBER_NAME_TAKEN,
                    f"A class pattern matches an attribute named {name}.",
                    file.location_of_node(node),
                )


def _references(
    context: AnalyzedWorkspace, file: SourceFile, name: str, source_class: ast.ClassDef, target_class: ast.ClassDef
) -> list[ast.Name]:
    """The `Source` in each `Source.name`; refuses any other use of an attribute with the name."""
    source_symbol = symbol_of_class(context, file, source_class)
    module = context.bindings.module_of_file(file.path)
    receivers = []
    occurrences = [o for o in context.bindings.occurrences if o.symbol.kind is SymbolKind.ATTRIBUTE and o.symbol.name == name]
    for occurrence in sorted(occurrences, key=lambda o: (o.file, o.start_offset)):
        use_file = context.file(occurrence.file)
        where = use_file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)

        def not_movable(why: str) -> RefusalError:
            return _refuse(MoveStaticMemberCodes.REFERENCE_NOT_MOVABLE, f"This use of {name} {why}.", where)

        receiver = occurrence.node.value
        if occurrence.file != file.path:
            raise not_movable("is in another file; moving between files is not supported")
        if not isinstance(receiver, ast.Name) or _class_named_by(context, file, receiver) is not source_class:
            raise not_movable(
                f"is not written {source_class.name}.{name}: a reference through an instance, self, cls or another "
                "expression might find a subclass's or an instance's attribute instead"
            )
        node = context.parents.of(file, occurrence.node)
        while node is not None:
            if isinstance(node, _STRING_WITH_SOURCE_TEXT_NODES):
                raise not_movable("is inside an f-string or template string, which can show its source text")
            scope = module.scope_of(node)
            if scope is not None and node is not file.tree and target_class.name in scope.bound_names:
                raise not_movable(f"is in a scope that binds {target_class.name}, which would hide the target")
            node = context.parents.of(file, node)
        receivers.append(receiver)
    return receivers


def _edits_moving_the_member(
    workspace: Workspace,
    file: SourceFile,
    member: ast.stmt,
    source_class: ast.ClassDef,
    target_class: ast.ClassDef,
    location: Location,
) -> list[TextEdit]:
    newline = newline_of(file.text)

    def indentation_of(class_node: ast.ClassDef) -> str:
        first = statement_start(file, class_node.body[0])
        return file.text[file.line_start_offset(file.position_of_offset(first).line) : first]

    if indentation_of(source_class) != indentation_of(target_class) or indentation_of(target_class).strip(" \t"):
        raise _refuse(
            MoveStaticMemberCodes.TARGET_NOT_USABLE,
            "The two classes indent their bodies differently, or a body does not start on its own line.",
            location,
        )
    last_statement = target_class.body[-1]
    if not statement_fills_its_lines(file, last_statement):
        raise _refuse(MoveStaticMemberCodes.TARGET_NOT_USABLE, "The last statement of the target does not fill its lines.", location)
    start, end = lines_of_statement(file, member)
    moved_text = file.text[start:end]
    if not moved_text.endswith(("\n", "\r")):
        moved_text += newline
    separator = ""
    if isinstance(member, _FUNCTION_NODES):
        separator = newline
    insert_at = lines_of_statement(file, last_statement)[1]
    if not file.text[:insert_at].endswith(("\n", "\r")):
        separator = newline + separator
    text_before = file.text[:start]
    if member is source_class.body[0] or re.search(r"(?:^|\n)[ \t]*\r?\n$", text_before):
        end += re.match(r"(?:[ \t]*\r?\n)*", file.text[end:]).end()
    return [
        workspace.edit(file.path, start, end, ""),
        workspace.edit(file.path, insert_at, insert_at, separator + moved_text),
    ]


def _verify_new_tree(
    new_file: SourceFile,
    file: SourceFile,
    member: ast.stmt,
    source_class: ast.ClassDef,
    target_class: ast.ClassDef,
    references: list[ast.Name],
) -> None:
    expected = copy.deepcopy(file.tree)
    copy_of = {id(original): copied for original, copied in zip(ast.walk(file.tree), ast.walk(expected))}
    moved = copy_of[id(member)]
    copy_of[id(source_class)].body.remove(moved)
    copy_of[id(target_class)].body.append(moved)
    for reference in references:
        copied = copy_of[id(reference)]
        copied.id = target_class.name
    if ast.dump(expected) != ast.dump(new_file.tree):
        raise _refuse(RefusalCodes.INTERNAL_VERIFICATION_FAILED, "The changed program is not the expected one.")


def _request_from_options(location: Location, options: dict) -> MoveStaticMemberRequest:
    for option in _UNSUPPORTED_BOOLEAN_OPTIONS:
        if options.get(option, False) is not False:
            raise ValueError(f'the option "{option}" is not supported by Python: moves stay within one file.')
    return MoveStaticMemberRequest(
        location.file, location.start, required_name(options, "target"), location.selection_pattern
    )


def _add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--target", required=True, help="the class to move the member to, such as Pricing")


DESCRIPTOR = RefactoringDescriptor(
    name="move-static-member",
    help="move a @staticmethod or literal class attribute to another closed class in the same file",
    location_kind=AtCursor(),
    request_class=MoveStaticMemberRequest,
    run=move_static_member,
    request_from_options=_request_from_options,
    add_command_line_options=_add_options,
    request_from_command_line=lambda location, arguments: MoveStaticMemberRequest(
        location.file, location.start, arguments.target, location.selection_pattern
    ),
)
