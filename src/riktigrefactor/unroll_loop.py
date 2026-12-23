"""Unroll Loop: replaces a small `for` loop over literal values with one copy of its body per value.

See docs/unroll-loop.md.
"""

from __future__ import annotations

import ast
import io
import re
from dataclasses import dataclass

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_set_from_outside import why_name_may_not_be_the_builtin
from riktigrefactor.protocol import (
    Location,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    UnrollLoopRequest,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import ScopeKind, Symbol, SymbolKind, analyze_workspace
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    statement_fills_its_lines,
    statement_start,
    string_continuation_lines,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class UnrollLoopCodes:
    """The refusal codes of Unroll Loop (see refusal-codes.md)."""

    NOT_A_FOR_LOOP = "not-a-for-loop"
    ITERABLE_NOT_LITERAL = "loop-iterable-not-literal"
    ITERATION_COUNT = "loop-iteration-count"
    TARGET_NOT_A_NAME = "loop-target-not-a-name"
    BREAK_OR_CONTINUE = "loop-break-or-continue"
    BODY_NOT_SUPPORTED = "loop-body-not-supported"
    LAYOUT_NOT_SUPPORTED = "loop-layout-not-supported"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


MOST_ITERATIONS = 10
SMALLEST_SHARED_INT = -5
LARGEST_SHARED_INT = 256
"""CPython has one object for each int in this range, so `is` sees the same objects when range's values become literals."""

_NESTED_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
_LOOP_NODES = (ast.For, ast.AsyncFor, ast.While)
_HEADER_END = re.compile(r"[ \t]*:[ \t]*(?:\r\n|\r|\n|$)")
_ELSE_LINE = re.compile(r"[ \t]*else[ \t]*:[ \t]*")


@dataclass(frozen=True)
class _LoopText:
    indentation: str
    body: str
    else_body: str
    ends_with_line_break: bool


@returning_refusals
def unroll_loop(request: UnrollLoopRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    loop = _loop_at(file, file.offset_of_position(request.position))
    location = file.location_of_offsets(
        file.start_offset(loop), file.start_offset(loop.body[0])
    )
    if not isinstance(loop.target, ast.Name):
        raise RefusalError(
            UnrollLoopCodes.TARGET_NOT_A_NAME,
            "The loop variable is not a single name.",
            file.location_of_node(loop.target),
        )
    value_texts = _value_texts(context, file, loop)
    _check_body(context, file, loop)
    loop_text = _loop_text(file, loop, location)
    newline = newline_of(file.text)
    target_text = file.text[
        file.start_offset(loop.target) : file.end_offset(loop.target)
    ]
    pieces = []
    for value_text in value_texts:
        pieces.append(f"{loop_text.indentation}{target_text} = {value_text}{newline}")
        pieces.append(loop_text.body)
    pieces.append(loop_text.else_body)
    replacement = "".join(pieces)
    if not loop_text.ends_with_line_break:
        replacement = replacement.rstrip("\r\n")
    start, end = lines_of_statement(file, loop)
    edits = (workspace.edit(file.path, start, end, replacement),)
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _verify_unrolled_statements(
        file, new_workspace.file(file.path), loop, target_text, value_texts
    )
    return Success(workspace.root_text, edits)


def _loop_at(file: SourceFile, offset: int) -> ast.For:
    """The innermost `for` statement whose header (from `for` to the start of its body) holds the offset."""
    found = None
    for node in ast.walk(file.tree):
        if isinstance(node, ast.For) and file.start_offset(
            node
        ) <= offset < file.start_offset(node.body[0]):
            if found is None or file.start_offset(node) > file.start_offset(found):
                found = node
    if found is None:
        raise RefusalError(
            UnrollLoopCodes.NOT_A_FOR_LOOP,
            "The cursor is not on the header of a for statement.",
        )
    return found


def _value_texts(
    context: AnalyzedWorkspace, file: SourceFile, loop: ast.For
) -> list[str]:
    """The source text of each value the loop variable takes, in order."""
    iterable = loop.iter
    if isinstance(iterable, (ast.Tuple, ast.List)) and all(
        _is_immutable_constant(e) for e in iterable.elts
    ):
        texts = [
            file.text[file.start_offset(e) : file.end_offset(e)] for e in iterable.elts
        ]
    elif _is_range_of_int_literals(iterable):
        arguments = [
            ast.literal_eval(syntax_trees.compilable(argument))
            for argument in iterable.args
        ]
        if len(arguments) == 3 and arguments[2] == 0:
            raise RefusalError(
                UnrollLoopCodes.ITERABLE_NOT_LITERAL,
                "The step of range is 0, so it raises.",
                file.location_of_node(iterable),
            )
        values = range(*arguments)
        if len(values) > MOST_ITERATIONS:
            raise _iteration_count_refusal(file, iterable, len(values))
        if any(
            not SMALLEST_SHARED_INT <= value <= LARGEST_SHARED_INT for value in values
        ):
            raise RefusalError(
                UnrollLoopCodes.ITERABLE_NOT_LITERAL,
                f"A value of range is outside {SMALLEST_SHARED_INT} to {LARGEST_SHARED_INT}, so as a literal it could "
                "be the same object as another equal literal, which `is` could see.",
                file.location_of_node(iterable),
            )
        _check_range_is_the_builtin(context, file, iterable.func)
        texts = [str(value) for value in values]
    else:
        raise RefusalError(
            UnrollLoopCodes.ITERABLE_NOT_LITERAL,
            "The loop is not over range(...) with int literals, or a tuple or list display of literals.",
            file.location_of_node(iterable),
        )
    if not 1 <= len(texts) <= MOST_ITERATIONS:
        raise _iteration_count_refusal(file, iterable, len(texts))
    return texts


def _iteration_count_refusal(
    file: SourceFile, iterable: ast.expr, count: int
) -> RefusalError:
    return RefusalError(
        UnrollLoopCodes.ITERATION_COUNT,
        f"The loop runs {count} times; Unroll Loop accepts 1 to {MOST_ITERATIONS}.",
        file.location_of_node(iterable),
    )


def _is_int_literal(node: ast.expr) -> bool:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        node = node.operand
    return isinstance(node, ast.Constant) and type(node.value) is int


def _is_immutable_constant(node: ast.expr) -> bool:
    if isinstance(node, ast.Tuple):
        return all(_is_immutable_constant(element) for element in node.elts)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return isinstance(node.operand, ast.Constant) and type(node.operand.value) in (
            int,
            float,
            complex,
        )
    return isinstance(node, ast.Constant)


def _is_range_of_int_literals(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "range"
        and 1 <= len(node.args) <= 3
        and not node.keywords
        and all(_is_int_literal(argument) for argument in node.args)
    )


def _check_range_is_the_builtin(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name
) -> None:
    """Without the call, nothing looks up `range`; that is safe only if it would have found the builtin."""
    bindings = context.bindings
    location = file.location_of_node(name)
    occurrences = bindings.module_of_file(file.path).occurrences_of_node(name)
    is_builtin = (
        len(occurrences) == 1
        and occurrences[0].symbol.kind is SymbolKind.BUILTIN
        and not occurrences[0].alternatives
        and occurrences[0].scope.kind is not ScopeKind.CLASS
    )
    if not is_builtin:
        raise RefusalError(
            UnrollLoopCodes.ITERABLE_NOT_LITERAL,
            "range here might not be the builtin: it is bound in the program, or looked up in a class body.",
            location,
        )
    module_global = Symbol(SymbolKind.BINDING, file.module_key, (), "range")
    star_imports = [
        use
        for use in bindings.module_of_file(file.path).dynamic_name_uses
        if use.kind == "star-import"
    ]
    if star_imports:
        raise RefusalError(
            UnrollLoopCodes.DYNAMIC_ACCESS_POSSIBLE,
            "The module has a star import, which could bind range.",
            file.location_of_offsets(
                star_imports[0].start_offset, star_imports[0].end_offset
            ),
        )
    submodule = f"{file.module_name}.range"
    if file.is_package_initializer and any(
        f.module_name == submodule for f in context.workspace.files.values()
    ):
        raise RefusalError(
            UnrollLoopCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"Importing the submodule {submodule} sets the package's global range.",
            location,
        )
    if bindings.global_may_be_rebound_elsewhere(module_global):
        raise RefusalError(
            UnrollLoopCodes.DYNAMIC_ACCESS_POSSIBLE,
            "Code may set the module's global range by its spelling, which would hide the builtin.",
            location,
        )
    for occurrence in bindings.occurrences:
        origin = bindings.origin_of(occurrence.symbol)
        is_builtins_module_or_its_range = (
            origin.kind is SymbolKind.EXTERNAL
            and origin.module == "builtins"
            and origin.name in ("", "range")
        )
        if is_builtins_module_or_its_range or occurrence.source_name == "__builtins__":
            raise RefusalError(
                UnrollLoopCodes.DYNAMIC_ACCESS_POSSIBLE,
                f"{occurrence.file} uses the builtins module, which could replace range.",
                context.file(occurrence.file).location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )
    reason = why_name_may_not_be_the_builtin(context, occurrences[0])
    if reason is not None:
        raise RefusalError(
            UnrollLoopCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"range here might not be the builtin: {reason}.",
            location,
        )


def _statements_run_by_this_loop(statements: list[ast.stmt]) -> list[ast.stmt]:
    """Statements in the same scope whose break or continue would belong to this loop, nested blocks included."""
    found = []
    for statement in statements:
        found.append(statement)
        if isinstance(statement, _NESTED_SCOPE_NODES):
            continue
        if isinstance(statement, _LOOP_NODES):
            found.extend(_statements_run_by_this_loop(statement.orelse))
            continue
        for _, value in ast.iter_fields(statement):
            if isinstance(value, list):
                blocks = [value]
                if value and isinstance(
                    value[0], (ast.ExceptHandler, newer_syntax.match_case)
                ):
                    blocks = [handler.body for handler in value]
                for block in blocks:
                    found.extend(
                        _statements_run_by_this_loop(
                            [s for s in block if isinstance(s, ast.stmt)]
                        )
                    )
    return found


def _statements_in_the_same_scope(statements: list[ast.stmt]) -> list[ast.stmt]:
    found = []
    for statement in statements:
        found.append(statement)
        if isinstance(statement, _NESTED_SCOPE_NODES):
            continue
        for node in ast.iter_child_nodes(statement):
            if isinstance(node, ast.stmt):
                found.extend(_statements_in_the_same_scope([node]))
            elif isinstance(node, (ast.ExceptHandler, newer_syntax.match_case)):
                found.extend(_statements_in_the_same_scope(node.body))
    return found


def _check_body(context: AnalyzedWorkspace, file: SourceFile, loop: ast.For) -> None:
    for statement in _statements_run_by_this_loop(loop.body):
        if isinstance(statement, (ast.Break, ast.Continue)):
            keyword = "break" if isinstance(statement, ast.Break) else "continue"
            raise RefusalError(
                UnrollLoopCodes.BREAK_OR_CONTINUE,
                f"The body has a {keyword} for this loop, which has no meaning without the loop.",
                file.location_of_node(statement),
            )
    is_in_function = _is_in_function(context, file, loop)
    for statement in _statements_in_the_same_scope([*loop.body, *loop.orelse]):
        if isinstance(statement, (ast.Global, ast.Nonlocal)):
            raise RefusalError(
                UnrollLoopCodes.BODY_NOT_SUPPORTED,
                "The loop has a global or nonlocal declaration, which cannot be repeated after the name is used.",
                file.location_of_node(statement),
            )
        if isinstance(statement, ast.AnnAssign) and not is_in_function:
            raise RefusalError(
                UnrollLoopCodes.BODY_NOT_SUPPORTED,
                "The loop has an annotated assignment outside a function, where the annotation is recorded.",
                file.location_of_node(statement),
            )


def _is_in_function(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    parent = context.parents.of(file, node)
    while parent is not None:
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return True
        if isinstance(parent, ast.ClassDef):
            return False
        parent = context.parents.of(file, parent)
    return False


def _line_of(file: SourceFile, offset: int) -> int:
    return file.position_of_offset(offset).line


def _end_of_line_with_break(file: SourceFile, line: int) -> int:
    if line < file.line_count:
        return file.line_start_offset(line + 1)
    return len(file.text)


def _indentation_of(file: SourceFile, statement: ast.stmt) -> str:
    start = statement_start(file, statement)
    return file.text[file.line_start_offset(_line_of(file, start)) : start]


def _loop_text(file: SourceFile, loop: ast.For, location: Location) -> _LoopText:
    def refuse(message: str) -> RefusalError:
        return RefusalError(UnrollLoopCodes.LAYOUT_NOT_SUPPORTED, message, location)

    if not statement_fills_its_lines(file, loop):
        raise refuse("The loop does not fill its own lines.")
    header_line = _line_of(file, file.start_offset(loop))
    header_rest = file.text[
        file.end_offset(loop.iter) : _end_of_line_with_break(file, header_line)
    ]
    if _line_of(
        file, file.end_offset(loop.iter)
    ) != header_line or not _HEADER_END.fullmatch(header_rest):
        raise refuse(
            "The loop's header is not alone on one line ending in a colon, without a comment."
        )
    if _line_of(file, file.start_offset(loop.body[0])) == header_line:
        raise refuse("The body starts on the header's line.")
    indentation = _indentation_of(file, loop)
    last_line = _line_of(file, file.end_offset(loop))
    body_last_line = last_line
    else_body = ""
    if loop.orelse:
        else_line = _else_line(file, loop)
        if else_line is None:
            raise refuse("The else clause is not alone on its line, without a comment.")
        body_last_line = else_line - 1
        else_body = _dedented_lines(
            file,
            else_line + 1,
            last_line,
            _indentation_of(file, loop.orelse[0]),
            indentation,
        )
    body = _dedented_lines(
        file,
        header_line + 1,
        body_last_line,
        _indentation_of(file, loop.body[0]),
        indentation,
    )
    if not body.endswith(("\n", "\r")):
        body += newline_of(file.text)
    _, end = lines_of_statement(file, loop)
    return _LoopText(
        indentation, body, else_body, file.text[:end].endswith(("\n", "\r"))
    )


def _else_line(file: SourceFile, loop: ast.For) -> int | None:
    """The line of `else:` when it is alone on its line; between the body and it there are only comments."""
    first = _line_of(file, file.end_offset(loop.body[-1])) + 1
    else_body_line = _line_of(file, file.start_offset(loop.orelse[0]))
    for line in range(first, else_body_line):
        text = file.text[file.line_start_offset(line) : file.line_text_end_offset(line)]
        if text.strip() == "" or text.lstrip(" \t").startswith("#"):
            continue
        if _ELSE_LINE.fullmatch(text):
            return line
        return None
    return None


def _dedented_lines(
    file: SourceFile, first_line: int, last_line: int, inner: str, outer: str
) -> str:
    """Lines whose indentation starts with `inner` get `outer` instead; lines inside a string are kept."""
    if not (inner.startswith(outer) and len(inner) > len(outer)):
        raise RefusalError(
            UnrollLoopCodes.LAYOUT_NOT_SUPPORTED,
            "The body's indentation does not extend the loop's.",
        )
    start = file.line_start_offset(first_line)
    end = _end_of_line_with_break(file, last_line)
    untouchable = string_continuation_lines(file.text)
    lines = []
    for number, line in enumerate(
        io.StringIO(file.text[start:end], newline=""), first_line
    ):
        if number not in untouchable and line.startswith(inner):
            line = outer + line[len(inner) :]
        lines.append(line)
    return "".join(lines)


def _block_path(
    tree: ast.Module, statement: ast.stmt
) -> list[tuple[ast.AST, str]] | None:
    """The (node, field) steps from the module down to the block that holds the statement."""

    def search(node: ast.AST) -> list[tuple[ast.AST, str]] | None:
        for name, value in ast.iter_fields(node):
            if isinstance(value, list):
                if any(item is statement for item in value):
                    return [(node, name)]
                for item in value:
                    if isinstance(item, ast.AST):
                        found = search(item)
                        if found is not None:
                            return [(node, name), *found]
            elif isinstance(value, ast.AST):
                found = search(value)
                if found is not None:
                    return [(node, name), *found]
        return None

    return search(tree)


def _verify_unrolled_statements(
    old_file: SourceFile,
    new_file: SourceFile,
    loop: ast.For,
    target_text: str,
    value_texts: list[str],
) -> None:
    """The block now holds, in place of the loop, an assignment and the same body syntax tree per value, then the else."""

    def failed(message: str) -> RefusalError:
        return RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            f"The unrolled loop is wrong: {message}",
        )

    path = _block_path(old_file.tree, loop)
    if path is None:
        raise failed("the loop's block was not found.")
    old_block = getattr(path[-1][0], path[-1][1])
    new_node: ast.AST = new_file.tree
    new_block: list = []
    for index, (old_node, field) in enumerate(path):
        new_value = getattr(new_node, field, None)
        if not isinstance(new_value, list):
            raise failed("the code around the loop changed.")
        if index == len(path) - 1:
            new_block = new_value
            break
        old_value = getattr(old_node, field)
        next_old = path[index + 1][0]
        position = next(i for i, item in enumerate(old_value) if item is next_old)
        new_node = new_value[position]
    position = next(i for i, item in enumerate(old_block) if item is loop)
    expected = list(old_block[:position])
    for value_text in value_texts:
        expected.append(syntax_trees.parse(f"{target_text} = {value_text}").body[0])
        expected.extend(loop.body)
    expected.extend(loop.orelse)
    expected.extend(old_block[position + 1 :])
    if [syntax_trees.dump(s) for s in new_block] != [
        syntax_trees.dump(s) for s in expected
    ]:
        raise failed("the statements that replace it are not the body once per value.")


DESCRIPTOR = RefactoringDescriptor(
    name="unroll-loop",
    help="replace a small for loop over literal values with a copy of its body per value",
    location_kind=AtCursor(),
    request_class=UnrollLoopRequest,
    run=unroll_loop,
)
