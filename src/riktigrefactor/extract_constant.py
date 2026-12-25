"""Extract Constant: moves a literal to a new module-level constant, and replaces it and equal literals with its name.

See docs/extract-constant.md.
"""

from __future__ import annotations

import argparse
import ast
import builtins
import io
import keyword
import unicodedata
from dataclasses import replace

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.all_occurrences import (
    advice_to_give_some,
    occurrences_in_scope,
    reasons_against,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.literals import is_immutable_literal
from riktigrefactor.members_with_a_role import role_of_global
from riktigrefactor.module_import_effects import names_of_submodules
from riktigrefactor.names_in_strings import find_access_by_spelling
from riktigrefactor.names_set_from_outside import (
    why_new_global_is_used_elsewhere,
    why_unspelled_global_may_be_set,
)
from riktigrefactor.protocol import (
    ADDITIONAL_OCCURRENCES_OPTION,
    ALL_OCCURRENCES_OPTION,
    ExtractConstantRequest,
    Location,
    Reason,
    RefusalCodes,
    RefusalError,
    RefusalForSeveralReasons,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
    locations_from_json,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    add_options_for_additional_occurrences,
    additional_occurrences_from_command_line,
    required_name,
)
from riktigrefactor.selection_pattern import (
    check_location_pattern,
    with_further_locations_found,
)
from riktigrefactor.semantics import (
    OccurrenceRole,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    expressions_by_span,
    is_fully_parenthesized,
    is_trivia,
    newline_of,
    parent_map,
    statement_start,
    string_continuation_lines,
)
from riktigrefactor.spelled_names import is_spelled_nowhere
from riktigrefactor.syntax_trees import is_same_code
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class ExtractConstantCodes:
    """The refusal codes of Extract Constant (see refusal-codes.md)."""

    NOT_A_LITERAL = "not-a-literal"
    OCCURRENCE_NOT_EQUAL = "occurrence-not-equal"
    LITERAL_POSITION_NOT_SUPPORTED = "literal-position-not-supported"
    MUTABLE_LITERAL_MAY_ESCAPE = "mutable-literal-may-escape"
    INVALID_CONSTANT_NAME = "invalid-constant-name"
    CONSTANT_NAME_TAKEN = "constant-name-taken"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


_DISPLAY_NODES = (ast.Dict, ast.List, ast.Set)
_STRING_WITH_SOURCE_TEXT_NODES = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)
)
_TYPE_PARAMETER_NODES = tuple(
    getattr(ast, name)
    for name in ("TypeAlias", "TypeVar", "ParamSpec", "TypeVarTuple")
    if hasattr(ast, name)
)


@experimental_refactoring
def extract_constant(request: ExtractConstantRequest, workspace: Workspace) -> Result:
    if request.all_occurrences:
        return _extract_with_every_occurrence(request, workspace)
    return _extract(request, workspace)


def _extract_with_every_occurrence(
    request: ExtractConstantRequest, workspace: Workspace
) -> Success:
    """As if every other occurrence were given, or a refusal with a reason for each that cannot be replaced."""
    location = Location(
        request.file, request.start, request.end, request.selection_pattern
    )
    check_location_pattern(location, workspace)
    file = workspace.file(request.file)
    selected = _expression_at(file, location, ExtractConstantCodes.NOT_A_LITERAL)
    if not _is_literal(selected):
        raise _not_a_literal(file, selected)
    found = occurrences_in_scope(file, None, [file.tree], selected)
    others = [node for node in found.values if node is not selected]

    def extract(additional: list[ast.expr]) -> Success:
        locations = tuple(file.location_of_node(node) for node in additional)
        given = replace(
            request, all_occurrences=False, additional_occurrences=locations
        )
        return _extract(given, workspace)

    parents = parent_map(file.tree)
    refused = reasons_against(
        lambda node: _check_occurrence(file, parents, node), [selected, *others]
    )
    reasons = [
        *refused.values(),
        *(
            Reason(
                ExtractConstantCodes.LITERAL_POSITION_NOT_SUPPORTED,
                "This pattern is the same literal, and a name would capture there instead of comparing.",
                file.location_of_node(pattern),
            )
            for pattern in found.singleton_patterns
        ),
    ]
    if not reasons:
        return replace(extract(others), replaced_occurrences=1 + len(others))
    reasons.sort(key=lambda reason: reason.location.start)
    safe = [node for node in others if id(node) not in refused]
    if safe and id(selected) not in refused:
        try:
            extract(safe)
        except RefusalError as refusal:
            reasons.append(refusal.to_reason())
        else:
            advice = advice_to_give_some([file.location_of_node(node) for node in safe])
            reasons[0] = replace(reasons[0], suggestion=advice)
    raise RefusalForSeveralReasons(reasons)


def _extract(request: ExtractConstantRequest, workspace: Workspace) -> Success:
    request = with_further_locations_found(request, workspace)
    selected_location = Location(
        request.file, request.start, request.end, request.selection_pattern
    )
    for location in (selected_location, *request.additional_occurrences):
        check_location_pattern(location, workspace)
    _check_constant_name(request.new_name)
    file = workspace.file(request.file)
    parents = parent_map(file.tree)
    selected = _expression_at(
        file, selected_location, ExtractConstantCodes.NOT_A_LITERAL
    )
    if not _is_literal(selected):
        raise _not_a_literal(file, selected)
    occurrences = [
        selected,
        *_additional_occurrences(
            workspace, file, selected, request.additional_occurrences
        ),
    ]
    for occurrence in occurrences:
        _check_occurrence(file, parents, occurrence)

    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    constant = Symbol(SymbolKind.BINDING, file.module_key, (), request.new_name)
    _check_name_is_free(context, file, request.new_name, constant)
    if is_spelled_nowhere(workspace, request.new_name):
        why = why_unspelled_global_may_be_set(context, file, request.new_name)
        if why is not None:
            raise RefusalError(
                ExtractConstantCodes.CONSTANT_NAME_TAKEN,
                f"{request.new_name} cannot be a new name of the module {file.module_key}: {why[0]}.",
                why[1],
            )
    else:
        _check_dynamic_access(context, constant)

    insertion = _definition_edit(workspace, file, request.new_name, selected)
    if any(
        file.start_offset(occurrence) < file.offset_of_position(insertion.start)
        for occurrence in occurrences
    ):
        raise RefusalError(
            RefusalCodes.NOT_IMPLEMENTED,
            "A literal is before the place where the constant would be defined.",
        )
    replacements = [
        _replacement_edit(workspace, file, request.new_name, occurrence)
        for occurrence in occurrences
    ]
    edits = sorted(
        [insertion, *replacements],
        key=lambda edit: (edit.start.line, edit.start.column),
    )
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _verify_constant(
        context, new_workspace, file, constant, selected, edits, replacements
    )
    return Success(workspace.root_text, tuple(edits))


def _not_a_literal(file: SourceFile, selected: ast.expr) -> RefusalError:
    return RefusalError(
        ExtractConstantCodes.NOT_A_LITERAL,
        "The selection is not a literal that Extract Constant accepts: a number, string, bytes, True, False, "
        "None, ..., a signed number, a tuple of these, or a dict, list, or set display of these.",
        file.location_of_node(selected),
    )


def _check_dynamic_access(context: AnalyzedWorkspace, constant: Symbol) -> None:
    for _, description, where in find_access_by_spelling(context, [constant]):
        raise RefusalError(
            ExtractConstantCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may see or use the new module name {constant.name} by its spelling.",
            where,
        )


# ---- names --------------------------------------------------------------------------------------------------


def _check_constant_name(name: str) -> None:
    if not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name):
        raise RefusalError(
            ExtractConstantCodes.INVALID_CONSTANT_NAME,
            f"{name!r} is not a valid identifier.",
        )
    if unicodedata.normalize("NFKC", name) != name:
        raise RefusalError(
            ExtractConstantCodes.INVALID_CONSTANT_NAME,
            f"{name!r} is not NFKC-normalized, so Python would read it as a different name.",
        )
    if name.startswith("__"):
        raise RefusalError(
            ExtractConstantCodes.INVALID_CONSTANT_NAME,
            f"{name} starts with two underscores: Python mangles such a name inside a class, or looks a dunder "
            "name up by its spelling.",
        )


def _check_name_is_free(
    context: AnalyzedWorkspace, file: SourceFile, name: str, constant: Symbol
) -> None:
    def taken(why: str) -> RefusalError:
        return RefusalError(
            ExtractConstantCodes.CONSTANT_NAME_TAKEN,
            f"{name} cannot be a new name of the module {file.module_key}: {why}.",
            suggestion="Choose another name.",
        )

    if hasattr(builtins, name):
        raise taken("it is a builtin")
    if context.bindings.occurrences_of(constant):
        raise taken("the module already has it, or other code uses it")
    for occurrence in context.bindings.occurrences_in_file(file.path):
        if (
            occurrence.symbol.name == name
            and occurrence.symbol.kind is not SymbolKind.ATTRIBUTE
        ):
            raise taken("the file already uses the name")
    if f"{file.module_key}.{name}" in context.workspace.modules or (
        name in names_of_submodules(context.workspace, file)
    ):
        raise taken("it is, or may be, the name of a submodule")
    role = role_of_global(context, file, name)
    if role is not None:
        raise taken(role.why)
    used = why_new_global_is_used_elsewhere(context, file, name)
    if used is not None:
        raise taken(used[0])


# ---- the literal and its occurrences ------------------------------------------------------------------------


def _expression_at(file: SourceFile, location: Location, code: str) -> ast.expr:
    """The expression that the location covers exactly, ignoring whitespace and parentheses around it."""
    start = file.offset_of_position(location.start)
    end = file.offset_of_position(location.end)
    text = file.text
    by_span = expressions_by_span(file)
    while start < end:
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        node = by_span.get((start, end))
        if node is not None:
            return node
        if not (start < end and text[start] == "(" and text[end - 1] == ")"):
            break
        start, end = start + 1, end - 1
    raise RefusalError(
        code,
        "The location is not exactly one expression.",
        file.location_of_offsets(start, end),
    )


def _is_display_of_immutable_literals(node: ast.AST) -> bool:
    if isinstance(node, ast.Dict):
        return all(
            key is not None and is_immutable_literal(key) for key in node.keys
        ) and all(is_immutable_literal(value) for value in node.values)
    if isinstance(node, (ast.List, ast.Set)):
        return all(is_immutable_literal(element) for element in node.elts)
    return False


def _is_literal(node: ast.AST) -> bool:
    return is_immutable_literal(node) or _is_display_of_immutable_literals(node)


def _additional_occurrences(
    workspace: Workspace,
    file: SourceFile,
    selected: ast.expr,
    locations: tuple[Location, ...],
) -> list[ast.expr]:
    found: list[ast.expr] = []
    for location in locations:
        if workspace.file(location.file).path != file.path:
            raise RefusalError(
                ExtractConstantCodes.LITERAL_POSITION_NOT_SUPPORTED,
                "An additional occurrence is in another file; the constant can replace literals only in the file "
                "where it is defined.",
                location,
            )
        node = _expression_at(file, location, ExtractConstantCodes.OCCURRENCE_NOT_EQUAL)
        if not is_same_code(node, selected):
            raise RefusalError(
                ExtractConstantCodes.OCCURRENCE_NOT_EQUAL,
                "The additional occurrence is not a literal written the same as the selection, so it may be a "
                "different value (1, 1.0, and True are equal but different).",
                file.location_of_node(node),
            )
        if any(node is other for other in (selected, *found)):
            raise RefusalError(
                RefusalCodes.INVALID_SELECTION,
                "The same occurrence is given twice.",
                file.location_of_node(node),
            )
        found.append(node)
    return found


def _check_occurrence(
    file: SourceFile, parents: dict[int, ast.AST], node: ast.expr
) -> None:
    _check_position(file, parents, node)
    if isinstance(node, _DISPLAY_NODES):
        _check_use_cannot_change_or_reveal(file, parents, node)


def _check_position(
    file: SourceFile, parents: dict[int, ast.AST], node: ast.expr
) -> None:
    """A name must be able to stand where the literal is, and mean the same there."""

    def refuse(why: str) -> RefusalError:
        return RefusalError(
            ExtractConstantCodes.LITERAL_POSITION_NOT_SUPPORTED,
            f"The literal is {why}, where a name would not behave the same.",
            file.location_of_node(node),
        )

    parent = parents.get(id(node))
    if isinstance(parent, ast.Expr):
        raise refuse("a whole expression statement, such as a docstring")
    is_evaluated_in_a_function = False
    child = node
    while parent is not None:
        if isinstance(parent, _STRING_WITH_SOURCE_TEXT_NODES):
            raise refuse("in an f-string or template string")
        if isinstance(parent, newer_syntax.pattern):
            raise refuse("in a match pattern")
        if isinstance(parent, _TYPE_PARAMETER_NODES):
            raise refuse("in a type alias or type parameter")
        if _is_annotation(parent, child):
            raise refuse("in an annotation")
        if not is_evaluated_in_a_function:
            if (
                isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef))
                and any(s is child for s in parent.body)
            ) or (isinstance(parent, ast.Lambda) and parent.body is child):
                is_evaluated_in_a_function = True
            elif isinstance(parent, ast.ClassDef) and any(
                s is child for s in parent.body
            ):
                raise refuse(
                    "evaluated in a class body, where a name is looked up in the class namespace first"
                )
        child, parent = parent, parents.get(id(parent))


def _is_annotation(parent: ast.AST, child: ast.AST) -> bool:
    if isinstance(parent, (ast.arg, ast.AnnAssign)):
        return parent.annotation is child
    if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return parent.returns is child
    return False


def _check_use_cannot_change_or_reveal(
    file: SourceFile, parents: dict[int, ast.AST], node: ast.expr
) -> None:
    """One shared dict, list, or set is safe only where no code can get hold of it."""
    parent = parents.get(id(node))
    is_safe = False
    if isinstance(parent, ast.Subscript) and parent.value is node:
        is_safe = isinstance(parent.ctx, ast.Load) and isinstance(
            node, (ast.Dict, ast.List)
        )
    elif isinstance(parent, ast.Attribute) and parent.value is node:
        call = parents.get(id(parent))
        is_safe = (
            isinstance(node, ast.Dict)
            and parent.attr == "get"
            and isinstance(call, ast.Call)
            and call.func is parent
            and 1 <= len(call.args) <= 2
            and not call.keywords
            and not any(isinstance(argument, ast.Starred) for argument in call.args)
        )
    elif isinstance(parent, ast.Compare):
        is_safe = (
            len(parent.ops) == 1
            and isinstance(parent.ops[0], (ast.In, ast.NotIn))
            and parent.comparators[0] is node
        )
    if not is_safe:
        raise RefusalError(
            ExtractConstantCodes.MUTABLE_LITERAL_MAY_ESCAPE,
            "A constant is one object shared by every use, and this dict, list, or set could be changed or kept "
            "here. Extract Constant accepts a display only where it is read with [key], with .get(key) or "
            ".get(key, default) on a dict, or as the right operand of in or not in.",
            file.location_of_node(node),
        )


# ---- edits --------------------------------------------------------------------------------------------------


def _definition_edit(
    workspace: Workspace, file: SourceFile, name: str, selected: ast.expr
) -> TextEdit:
    """Defines the constant after the docstring and imports at the top of the module, before any other code runs."""
    newline = newline_of(file.text)
    definition = f"{name} = {_value_text(file, selected)}"
    body = file.tree.body
    header_length = 0
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
    ):
        header_length = 1
    while header_length < len(body) and isinstance(
        body[header_length], (ast.Import, ast.ImportFrom)
    ):
        header_length += 1
    if header_length == 0:
        first = body[0]
        offset = file.line_start_offset(
            file.position_of_offset(statement_start(file, first)).line
        )
        blank_lines = newline
        if isinstance(first, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            blank_lines += newline
        return workspace.edit(
            file.path, offset, offset, definition + newline + blank_lines
        )
    last = body[header_length - 1]
    last_line = file.position_of_offset(file.end_offset(last)).line
    if not is_trivia(
        file.text[file.end_offset(last) : file.line_text_end_offset(last_line)]
    ):
        raise RefusalError(
            RefusalCodes.NOT_IMPLEMENTED,
            "The last import at the top of the module shares its line with other code, so there is no line to "
            "define the constant on.",
            file.location_of_node(last),
        )
    if last_line < file.line_count:
        offset = file.line_start_offset(last_line + 1)
        return workspace.edit(file.path, offset, offset, newline + definition + newline)
    offset = len(file.text)
    return workspace.edit(
        file.path, offset, offset, newline + newline + definition + newline
    )


def _value_text(file: SourceFile, selected: ast.expr) -> str:
    """The literal's text, with its continuation lines dedented as far as the line it starts on."""
    start, end = file.start_offset(selected), file.end_offset(selected)
    first_line = file.position_of_offset(start).line
    line_start = file.line_start_offset(first_line)
    line_text = file.text[line_start:start]
    indentation = line_text[: len(line_text) - len(line_text.lstrip(" \t"))]
    inside_strings = string_continuation_lines(file.text)
    lines = []
    for number, line in enumerate(
        io.StringIO(file.text[start:end], newline=""), first_line
    ):
        if (
            number != first_line
            and number not in inside_strings
            and line.startswith(indentation)
        ):
            line = line[len(indentation) :]
        lines.append(line)
    text = "".join(lines)
    spans_lines = "\n" in text or "\r" in text
    if (
        spans_lines
        and not isinstance(selected, _DISPLAY_NODES)
        and not is_fully_parenthesized(text)
    ):
        text = f"({text})"
    return text


def _continues_identifier(character: str) -> bool:
    return ("a" + character).isidentifier()


def _replacement_edit(
    workspace: Workspace, file: SourceFile, name: str, node: ast.expr
) -> TextEdit:
    """The name, with a space where it would otherwise run into a keyword or name next to it, as in `return"x"`."""
    start, end = file.start_offset(node), file.end_offset(node)
    text = name
    if start > 0 and _continues_identifier(file.text[start - 1]):
        text = " " + text
    if end < len(file.text) and _continues_identifier(file.text[end]):
        text = text + " "
    return workspace.edit(file.path, start, end, text)


# ---- verification -------------------------------------------------------------------------------------------


def _verify_constant(
    context: AnalyzedWorkspace,
    new_workspace: Workspace,
    file: SourceFile,
    constant: Symbol,
    selected: ast.expr,
    edits: list[TextEdit],
    replacements: list[TextEdit],
) -> None:
    """The new module name is bound once, to the same literal, and read exactly where the literals were."""

    def failed(why: str) -> RefusalError:
        return RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED, f"Extract Constant: {why}."
        )

    new_file = new_workspace.file(file.path)
    after = analyze_workspace(new_workspace)
    definitions = [
        statement
        for statement in new_file.tree.body
        if isinstance(statement, ast.Assign)
        and len(statement.targets) == 1
        and isinstance(statement.targets[0], ast.Name)
        and statement.targets[0].id == constant.name
    ]
    if len(definitions) != 1 or not is_same_code(definitions[0].value, selected):
        raise failed(
            "the constant is not defined once, at module level, as the selected literal"
        )
    _definition, *replaced_spans = _spans_after_edits(file, edits)
    uses = after.occurrences_of(constant)
    writes = [o for o in uses if o.role is not OccurrenceRole.READ]
    reads = [o for o in uses if o.role is OccurrenceRole.READ]
    defined_at = new_file.start_offset(definitions[0].targets[0])
    if [(o.file, o.start_offset) for o in writes] != [(file.path, defined_at)] or len(
        reads
    ) != len(replacements):
        raise failed("the constant is not used exactly where the literals were")
    if any(read.file != file.path or read.alternatives for read in reads):
        raise failed("a use of the constant could find another name")
    reads.sort(key=lambda read: read.start_offset)
    for read, (start, end) in zip(reads, replaced_spans):
        if not (start <= read.start_offset and read.end_offset <= end):
            raise failed("the constant is used where no literal was")
    if any(
        o.symbol.name == constant.name and o.symbol != constant
        for o in after.occurrences_in_file(file.path)
    ):
        raise failed("the constant's name means something else somewhere in the file")
    if not is_same_code(
        _with_literal_for_name(new_file.text, constant.name, selected), file.tree
    ):
        raise failed(
            "the module is not the same as before, once the constant's name is read as the literal"
        )
    before_count = len(context.bindings.occurrences_in_file(file.path))
    if len(after.occurrences_in_file(file.path)) != before_count + len(uses):
        raise failed("names other than the constant appeared or disappeared")


def _with_literal_for_name(text: str, name: str, literal: ast.expr) -> ast.Module:
    """The module without the constant's definition, with the literal wherever the constant's name is."""

    class NameToLiteral(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.AST:
            if node.id == name:
                return literal
            return node

    tree = syntax_trees.parse(text)
    tree.body = [
        statement
        for statement in tree.body
        if not (
            isinstance(statement, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == name for t in statement.targets)
        )
    ]
    return NameToLiteral().visit(tree)


def _spans_after_edits(
    file: SourceFile, edits: list[TextEdit]
) -> list[tuple[int, int]]:
    """Where the new text of each edit is; the edits are in the order of the file."""
    spans = []
    shift = 0
    for edit in edits:
        start = file.offset_of_position(edit.start) + shift
        end = start + len(edit.new_text)
        spans.append((start, end))
        shift = end - file.offset_of_position(edit.end)
    return spans


def _add_constant_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--new-name", required=True, help="the name of the new constant"
    )
    add_options_for_additional_occurrences(
        command,
        "another literal in the same file, written the same, to replace with the constant; may be repeated",
        "the file",
    )


def _constant_request_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> ExtractConstantRequest:
    also = additional_occurrences_from_command_line(location, arguments)
    return ExtractConstantRequest(
        location.file,
        location.start,
        location.end,
        arguments.new_name,
        also,
        location.selection_pattern,
        all_occurrences=arguments.all,
    )


DESCRIPTOR = RefactoringDescriptor(
    name="extract-constant",
    help="move a literal to a new module-level constant, and use its name in its place",
    location_kind=OverRange("the literal"),
    request_class=ExtractConstantRequest,
    run=extract_constant,
    request_from_options=lambda location, options: ExtractConstantRequest(
        location.file,
        location.start,
        location.end,
        required_name(options, "newName"),
        locations_from_json(
            options.get(ADDITIONAL_OCCURRENCES_OPTION, []), location.file
        ),
        location.selection_pattern,
        all_occurrences=true_or_false_option(options, ALL_OCCURRENCES_OPTION),
    ),
    add_command_line_options=_add_constant_options,
    request_from_command_line=_constant_request_from_command_line,
)
