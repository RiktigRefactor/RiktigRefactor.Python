"""Extract Constant: moves a literal to a new module-level constant, and replaces it and equal literals with its name.

See docs/extract-constant.md.
"""

import argparse
import ast
import builtins
import io
import keyword
import tokenize
import unicodedata

from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.names_of_test_frameworks import role_of_a_module_global
from riktigrefactor.protocol import (
    ExtractConstantRequest,
    Location,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    locations_from_json,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    parse_range,
    required_name,
)
from riktigrefactor.selection_pattern import check_location_pattern
from riktigrefactor.semantics import (
    OccurrenceRole,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    is_fully_parenthesized,
    is_trivia,
    newline_of,
    parent_map,
    statement_start,
    string_continuation_lines,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class ExtractConstantCodes:
    """The refusal codes of Extract Constant (see refusal-codes.md)."""

    NOT_A_LITERAL = "not-a-literal"
    OCCURRENCE_NOT_EQUAL = "occurrence-not-equal"
    LITERAL_POSITION_NOT_SUPPORTED = "literal-position-not-supported"
    MUTABLE_LITERAL_MAY_ESCAPE = "mutable-literal-may-escape"
    COMMENT_WOULD_BE_LOST = "comment-would-be-lost"
    INVALID_CONSTANT_NAME = "invalid-constant-name"
    CONSTANT_NAME_TAKEN = "constant-name-taken"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


_DISPLAY_NODES = (ast.Dict, ast.List, ast.Set)
_STRING_WITH_SOURCE_TEXT_NODES = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)
)
_NODES_PYTHON_MAY_FOLD = (
    ast.Tuple,
    ast.UnaryOp,
    ast.BinOp,
    ast.BoolOp,
    ast.Compare,
    ast.IfExp,
    ast.Subscript,
    ast.Slice,
    ast.List,
    ast.Set,
    ast.Dict,
    ast.Starred,
)
_TYPE_PARAMETER_NODES = tuple(
    getattr(ast, name)
    for name in ("TypeAlias", "TypeVar", "ParamSpec", "TypeVarTuple")
    if hasattr(ast, name)
)


@returning_refusals
def extract_constant(request: ExtractConstantRequest, workspace: Workspace) -> Result:
    selected_location = Location(
        request.file, request.start, request.end, request.selection_pattern
    )
    for location in (selected_location, *request.additional_occurrences):
        check_location_pattern(location, workspace)
    _check_constant_name(request.name)
    file = workspace.file(request.file)
    parents = parent_map(file.tree)
    selected = _expression_at(
        file, selected_location, ExtractConstantCodes.NOT_A_LITERAL
    )
    is_display = isinstance(selected, _DISPLAY_NODES)
    if not _is_literal(selected):
        raise RefusalError(
            ExtractConstantCodes.NOT_A_LITERAL,
            "The selection is not a literal that Extract Constant accepts: a number, string, bytes, True, False, "
            "None, ..., a signed number, a tuple of these, or a dict, list, or set display of these.",
            file.location_of_node(selected),
        )
    occurrences = [
        selected,
        *_additional_occurrences(
            workspace, file, selected, request.additional_occurrences
        ),
    ]
    for occurrence in occurrences:
        _check_position(file, parents, occurrence)
        if is_display:
            _check_use_cannot_change_or_reveal(file, parents, occurrence)
    _check_no_comment_is_lost(file, occurrences[1:])

    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    constant = Symbol(SymbolKind.BINDING, file.module_key, (), request.name)
    _check_name_is_free(context, file, request.name, constant)
    for _, description, where in find_dynamic_access(context, [constant]):
        raise RefusalError(
            ExtractConstantCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may see or use the new module name {request.name} by its spelling.",
            where,
        )

    insertion = _definition_edit(workspace, file, request.name, selected)
    if any(
        file.start_offset(occurrence) < file.offset_of_position(insertion.start)
        for occurrence in occurrences
    ):
        raise RefusalError(
            RefusalCodes.NOT_IMPLEMENTED,
            "A literal is before the place where the constant would be defined.",
        )
    replacements = [
        _replacement_edit(workspace, file, request.name, occurrence)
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
    if f"{file.module_key}.{name}" in context.workspace.modules:
        raise taken("it is the name of a submodule")
    role = role_of_a_module_global(name, context.workspace)
    if role is not None:
        raise taken(role)


# ---- the literal and its occurrences ------------------------------------------------------------------------


def _expression_at(file: SourceFile, location: Location, code: str) -> ast.expr:
    """The expression that the location covers exactly, ignoring whitespace and parentheses around it."""
    start = file.offset_of_position(location.start)
    end = file.offset_of_position(location.end)
    text = file.text
    by_span: dict[tuple[int, int], ast.expr] = {}
    for node in ast.walk(file.tree):
        if isinstance(node, ast.expr):
            by_span.setdefault((file.start_offset(node), file.end_offset(node)), node)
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


def _is_immutable_literal(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        operand = node.operand
        return isinstance(operand, ast.Constant) and type(operand.value) in (
            int,
            float,
            complex,
        )
    if isinstance(node, ast.Tuple):
        return all(_is_immutable_literal(element) for element in node.elts)
    return False


def _is_display_of_immutable_literals(node: ast.AST) -> bool:
    if isinstance(node, ast.Dict):
        return all(
            key is not None and _is_immutable_literal(key) for key in node.keys
        ) and all(_is_immutable_literal(value) for value in node.values)
    if isinstance(node, (ast.List, ast.Set)):
        return all(_is_immutable_literal(element) for element in node.elts)
    return False


def _is_literal(node: ast.AST) -> bool:
    return _is_immutable_literal(node) or _is_display_of_immutable_literals(node)


def _additional_occurrences(
    workspace: Workspace,
    file: SourceFile,
    selected: ast.expr,
    locations: tuple[Location, ...],
) -> list[ast.expr]:
    found: list[ast.expr] = []
    written = ast.dump(selected)
    for location in locations:
        if workspace.file(location.file).path != file.path:
            raise RefusalError(
                ExtractConstantCodes.LITERAL_POSITION_NOT_SUPPORTED,
                "An additional occurrence is in another file; the constant can replace literals only in the file "
                "where it is defined.",
                location,
            )
        node = _expression_at(file, location, ExtractConstantCodes.OCCURRENCE_NOT_EQUAL)
        if ast.dump(node) != written:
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
    if parent is not None and python_may_fold(parent):
        raise refuse(
            "part of a larger expression made only of literals, which Python may compute once when it compiles"
        )
    is_evaluated_in_a_function = False
    child = node
    while parent is not None:
        if isinstance(parent, _STRING_WITH_SOURCE_TEXT_NODES):
            raise refuse("in an f-string or template string")
        if isinstance(parent, ast.pattern):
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


def python_may_fold(expression: ast.AST) -> bool:
    """Whether CPython may compute the expression once, when it compiles, and share the value between functions."""
    return isinstance(expression, _NODES_PYTHON_MAY_FOLD) and _is_made_only_of_literals(
        expression
    )


def _is_made_only_of_literals(expression: ast.AST) -> bool:
    return all(
        _is_literal(child)
        for child in ast.iter_child_nodes(expression)
        if isinstance(child, ast.expr)
    )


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


def _check_no_comment_is_lost(file: SourceFile, replaced: list[ast.expr]) -> None:
    comment_offsets = []
    for token in tokenize.generate_tokens(io.StringIO(file.text).readline):
        if token.type == tokenize.COMMENT:
            comment_offsets.append(
                file.line_start_offset(token.start[0]) + token.start[1]
            )
    for node in replaced:
        start, end = file.start_offset(node), file.end_offset(node)
        if any(start <= offset < end for offset in comment_offsets):
            raise RefusalError(
                ExtractConstantCodes.COMMENT_WOULD_BE_LOST,
                "The additional occurrence contains a comment, which replacing it would delete.",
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
    if len(definitions) != 1 or ast.dump(definitions[0].value) != ast.dump(selected):
        raise failed(
            "the constant is not defined once, at module level, as the selected literal"
        )
    replaced_spans = [
        _span_after_edits(file, edits, replacement) for replacement in replacements
    ]
    uses = after.occurrences_of(constant)
    writes = [o for o in uses if o.role is not OccurrenceRole.READ]
    reads = [o for o in uses if o.role is OccurrenceRole.READ]
    defined_at = new_file.start_offset(definitions[0].targets[0])
    if [(o.file, o.start_offset) for o in writes] != [(file.path, defined_at)] or len(
        reads
    ) != len(replacements):
        raise failed("the constant is not used exactly where the literals were")
    for read in reads:
        if read.file != file.path or read.alternatives:
            raise failed("a use of the constant could find another name")
        if not any(
            start <= read.start_offset and read.end_offset <= end
            for start, end in replaced_spans
        ):
            raise failed("the constant is used where no literal was")
    if any(
        o.symbol.name == constant.name and o.symbol != constant
        for o in after.occurrences_in_file(file.path)
    ):
        raise failed("the constant's name means something else somewhere in the file")
    if ast.dump(
        _with_literal_for_name(new_file.text, constant.name, selected)
    ) != ast.dump(file.tree):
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

    tree = ast.parse(text)
    tree.body = [
        statement
        for statement in tree.body
        if not (
            isinstance(statement, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == name for t in statement.targets)
        )
    ]
    return NameToLiteral().visit(tree)


def _span_after_edits(
    file: SourceFile, edits: list[TextEdit], replacement: TextEdit
) -> tuple[int, int]:
    start = file.offset_of_position(replacement.start)
    shift = 0
    for edit in edits:
        edit_start, edit_end = (
            file.offset_of_position(edit.start),
            file.offset_of_position(edit.end),
        )
        if edit_end <= start and edit is not replacement:
            shift += len(edit.new_text) - (edit_end - edit_start)
    return start + shift, start + shift + len(replacement.new_text)


def _add_constant_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--name", required=True, help="the name of the new constant")
    command.add_argument(
        "--also",
        action="append",
        metavar="RANGE",
        help="another literal in the same file, written the same, to replace with the constant; may be repeated",
    )


def _constant_request_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> ExtractConstantRequest:
    also = tuple(
        Location(location.file, *parse_range(text)) for text in arguments.also or ()
    )
    return ExtractConstantRequest(
        location.file,
        location.start,
        location.end,
        arguments.name,
        also,
        location.selection_pattern,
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
        required_name(options, "name"),
        locations_from_json(options.get("additionalOccurrences", [])),
        location.selection_pattern,
    ),
    add_command_line_options=_add_constant_options,
    request_from_command_line=_constant_request_from_command_line,
)
