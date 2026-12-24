"""Simplify Constant Condition: replaces an `if` or `elif` whose condition literals alone decide with the branch that runs.

See docs/simplify-constant-condition.md.
"""

from __future__ import annotations

import ast
import copy
import io
import re
import symtable
import tokenize
import types
import warnings
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor import syntax_trees
from riktigrefactor.protocol import (
    RefusalCodes,
    RefusalError,
    Result,
    SimplifyConstantConditionRequest,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    parent_map,
    string_continuation_lines,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class SimplifyConstantConditionCodes:
    """The refusal codes of Simplify Constant Condition (see refusal-codes.md)."""

    NOT_AN_IF_STATEMENT = "not-an-if-statement"
    CONDITION_NOT_CONSTANT = "condition-not-constant"
    CONDITION_RAISES = "condition-raises"
    COMMENT_WOULD_BE_LOST = "comment-would-be-lost"
    LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"
    DROPPED_CODE_CHANGES_SCOPES = "dropped-code-changes-scopes"
    FUNCTION_KIND_WOULD_CHANGE = "function-kind-would-change"
    CLASS_CELL_WOULD_CHANGE = "class-cell-would-change"
    DROPPED_ANNOTATION = "dropped-annotation"
    DOCSTRING_WOULD_CHANGE = "docstring-would-change"


_NUMBER_TYPES = (int, float, complex)
"""`bool` is a subclass of `int`, so `True` and `False` count as numbers, as they do for `==`."""
_LITERAL_KINDS: tuple[tuple[type, ...], ...] = (
    _NUMBER_TYPES,
    (str,),
    (bytes,),
    (type(None),),
)
_COMPARISON_OPERATORS = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
_ELSE_LINE = re.compile(r"[ \t]*else[ \t]*:")
_GENERATOR_AND_COROUTINE_FLAGS = 0x20 | 0x80 | 0x100 | 0x200
"""CO_GENERATOR, CO_COROUTINE, CO_ITERABLE_COROUTINE, and CO_ASYNC_GENERATOR (see the `inspect` module)."""


@dataclass(frozen=True)
class _Replacement:
    """One text edit, and the spans of the original text whose content it drops."""

    start: int
    end: int
    new_text: str
    removed_spans: tuple[tuple[int, int], ...]


@experimental_refactoring
def simplify_constant_condition(
    request: SimplifyConstantConditionRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    parents = parent_map(file.tree)
    statement = _if_statement_at(file, file.offset_of_position(request.position))
    parent = parents.get(id(statement))
    is_elif = _is_elif(file, statement, parent)
    condition_is_true = _constant_truth_value(file, statement.test)
    kept = statement.body if condition_is_true else statement.orelse
    dropped = [
        statement.test,
        *(statement.orelse if condition_is_true else statement.body),
    ]
    expected_tree, expected_parent = _expected_tree(
        file.tree, statement, parent, kept, is_elif
    )
    _check_no_annotation_is_dropped(file, parents, statement, dropped)
    _check_docstring_stays(file, statement, parent, expected_parent)
    if is_elif:
        replacement = _elif_replacement(file, statement, condition_is_true)
    else:
        replacement = _if_replacement(
            file, statement, condition_is_true, _block_of(parent, statement)
        )
    _check_no_comment_is_removed(file, replacement.removed_spans)
    edits = (
        workspace.edit(
            file.path, replacement.start, replacement.end, replacement.new_text
        ),
    )
    new_text = workspace.apply_edits(edits)[file.path]
    _check_scopes_stay(file, new_text, dropped)
    _check_enclosing_code_stays(file, parents, statement, new_text)
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    if syntax_trees.dump(new_workspace.file(file.path).tree) != syntax_trees.dump(
        expected_tree
    ):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The simplified code is not the original with the if statement replaced by the branch that runs.",
        )
    return Success(workspace.root_text, edits)


def _if_statement_at(file: SourceFile, offset: int) -> ast.If:
    """The innermost `if` statement whose header (from `if` or `elif` to the start of its body) holds the offset."""
    found = None
    for node in ast.walk(file.tree):
        if isinstance(node, ast.If) and file.start_offset(
            node
        ) <= offset < file.start_offset(node.body[0]):
            if found is None or file.start_offset(node) > file.start_offset(found):
                found = node
    if found is None:
        raise RefusalError(
            SimplifyConstantConditionCodes.NOT_AN_IF_STATEMENT,
            "The cursor is not on the header of an if statement or an elif clause.",
        )
    return found


def _is_elif(file: SourceFile, statement: ast.If, parent: ast.AST | None) -> bool:
    """Whether the statement is written `elif`, rather than as the only statement of an `else` block."""
    if not (isinstance(parent, ast.If) and parent.orelse == [statement]):
        return False
    return file.text.startswith("elif", file.start_offset(statement))


def _literal_kind(node: ast.expr) -> tuple[type, ...] | None:
    """The kind of a literal operand of a comparison (a number, maybe signed, a string, bytes, or None)."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        if _literal_kind(node.operand) is _NUMBER_TYPES:
            return _NUMBER_TYPES
        return None
    if not isinstance(node, ast.Constant):
        return None
    for kind in _LITERAL_KINDS:
        if isinstance(node.value, kind):
            return kind
    return None


def _first_part_that_is_not_constant(node: ast.expr) -> ast.expr | None:
    """None when the condition is made only of literals, `not`, `and`, `or`, and comparisons of literals of a kind."""
    if isinstance(node, ast.BoolOp):
        for value in node.values:
            found = _first_part_that_is_not_constant(value)
            if found is not None:
                return found
        return None
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _first_part_that_is_not_constant(node.operand)
    if isinstance(node, ast.Compare):
        operands = [node.left, *node.comparators]
        for operand in operands:
            if _literal_kind(operand) is None:
                return operand
        for operator, left, right in zip(node.ops, operands, operands[1:]):
            if not isinstance(operator, _COMPARISON_OPERATORS) or _literal_kind(
                left
            ) is not _literal_kind(right):
                return node
        return None
    if _literal_kind(node) is None:
        return node
    return None


def _constant_truth_value(file: SourceFile, test: ast.expr) -> bool:
    not_constant = _first_part_that_is_not_constant(test)
    if not_constant is not None:
        raise RefusalError(
            SimplifyConstantConditionCodes.CONDITION_NOT_CONSTANT,
            "The condition is not made only of literals (numbers, strings, bytes, True, False, None), not, and, or, "
            "and ==, !=, <, <=, >, >= between literals of the same kind.",
            file.location_of_node(not_constant),
        )
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            value = eval(
                compile(
                    syntax_trees.compilable(ast.Expression(test)), file.path, "eval"
                ),
                {"__builtins__": {}},
            )
            return bool(value)
    except Exception as error:
        raise RefusalError(
            SimplifyConstantConditionCodes.CONDITION_RAISES,
            f"Evaluating the condition raises {type(error).__name__}: {error}",
            file.location_of_node(test),
        ) from None


def _block_of(parent: ast.AST | None, statement: ast.stmt) -> list[ast.stmt]:
    for _, value in ast.iter_fields(parent):
        if isinstance(value, list) and any(item is statement for item in value):
            return value
    raise RefusalError(
        RefusalCodes.INTERNAL_VERIFICATION_FAILED,
        "The if statement's block was not found.",
    )


def _expected_tree(
    tree: ast.Module,
    statement: ast.If,
    parent: ast.AST,
    kept: list[ast.stmt],
    is_elif: bool,
) -> tuple[ast.Module, ast.AST]:
    """The module with the `if` statement replaced by the statements that run (`pass` if the block would be empty).

    Also returns the node that holds the `if` statement, in the new module.
    """
    nodes = list(ast.walk(tree))
    expected = copy.deepcopy(tree)
    expected_nodes = list(ast.walk(expected))
    expected_parent = expected_nodes[
        next(i for i, node in enumerate(nodes) if node is parent)
    ]
    expected_statement = expected_nodes[
        next(i for i, node in enumerate(nodes) if node is statement)
    ]
    expected_kept = (
        expected_statement.body if kept is statement.body else expected_statement.orelse
    )
    if is_elif:
        expected_parent.orelse = expected_kept
        return expected, expected_parent
    block = _block_of(expected_parent, expected_statement)
    position = next(i for i, item in enumerate(block) if item is expected_statement)
    replacement = list(expected_kept)
    if (
        len(block) == 1
        and not replacement
        and not isinstance(expected_parent, ast.Module)
    ):
        replacement = [ast.Pass()]
    block[position : position + 1] = replacement
    return expected, expected_parent


def _check_docstring_stays(
    file: SourceFile, statement: ast.If, parent: ast.AST, expected_parent: ast.AST
) -> None:
    """A string that becomes the first statement of a module, class, or function body becomes its docstring."""
    if not isinstance(
        parent, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        return
    if ast.get_docstring(expected_parent, clean=False) != ast.get_docstring(
        parent, clean=False
    ):
        raise RefusalError(
            SimplifyConstantConditionCodes.DOCSTRING_WOULD_CHANGE,
            "A string would become the first statement of its body, and so its docstring.",
            file.location_of_offsets(
                file.start_offset(statement), file.end_offset(statement.test)
            ),
        )


def _scope_owner(parents: dict[int, ast.AST], node: ast.AST) -> ast.AST:
    """The innermost function, class, or module whose own code the node is in (statements are never in a lambda)."""
    parent = parents.get(id(node))
    while not isinstance(
        parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)
    ):
        parent = parents[id(parent)]
    return parent


def _nodes_of_the_same_scope(nodes: list[ast.AST]) -> Iterator[ast.AST]:
    """The nodes and their descendants, without the bodies of nested functions and classes."""
    for node in nodes:
        yield node
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            continue
        yield from _nodes_of_the_same_scope(list(ast.iter_child_nodes(node)))


def _check_no_annotation_is_dropped(
    file: SourceFile,
    parents: dict[int, ast.AST],
    statement: ast.If,
    dropped: list[ast.AST],
) -> None:
    """A module or class body that holds an annotation has its annotations set up, even when the annotation never runs."""
    if isinstance(
        _scope_owner(parents, statement), (ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        return
    for node in _nodes_of_the_same_scope(dropped):
        if isinstance(node, ast.AnnAssign):
            raise RefusalError(
                SimplifyConstantConditionCodes.DROPPED_ANNOTATION,
                "The dropped code has an annotated assignment outside a function; its presence alone sets up the "
                "annotations of the module or class.",
                file.location_of_node(node),
            )


def _line_of(file: SourceFile, offset: int) -> int:
    return file.position_of_offset(offset).line


def _layout_refusal(file: SourceFile, statement: ast.If, message: str) -> RefusalError:
    return RefusalError(
        SimplifyConstantConditionCodes.LAYOUT_NOT_SUPPORTED,
        message,
        file.location_of_offsets(
            file.start_offset(statement), file.end_offset(statement.test)
        ),
    )


def _end_of_lines(file: SourceFile, last_line: int) -> int:
    """The offset after the line break of the line, or the end of the file."""
    if last_line < file.line_count:
        return file.line_start_offset(last_line + 1)
    return len(file.text)


def _indentation(file: SourceFile, offset: int) -> str:
    return file.text[file.line_start_offset(_line_of(file, offset)) : offset]


def _header_end_line(file: SourceFile, statement: ast.If) -> int:
    """The line of the colon that ends the header, which must be the last thing on it, apart from a comment."""
    position = file.end_offset(statement.test)
    while file.text[position] != ":":
        if file.text[position] == "#":
            position = file.text.index("\n", position)
        position += 1
    line = _line_of(file, position)
    rest = file.text[position + 1 : file.line_text_end_offset(line)].strip()
    if (
        not (rest == "" or rest.startswith("#"))
        or _line_of(file, file.start_offset(statement.body[0])) == line
    ):
        raise _layout_refusal(file, statement, "The body starts on the header's line.")
    return line


def _else_line(file: SourceFile, statement: ast.If) -> int:
    """The line of `else:`; between the body and it there are only blank and comment lines."""
    first = _line_of(file, file.end_offset(statement.body[-1])) + 1
    else_body_line = _line_of(file, file.start_offset(statement.orelse[0]))
    for line in range(first, else_body_line + 1):
        text = file.text[file.line_start_offset(line) : file.line_text_end_offset(line)]
        if text.strip() == "" or text.lstrip(" \t").startswith("#"):
            continue
        if _ELSE_LINE.match(text) and line != else_body_line:
            return line
        break
    raise _layout_refusal(
        file, statement, "The else block starts on the line of `else:`."
    )


@dataclass(frozen=True)
class _Clauses:
    """Offsets of an `if` statement's parts in whole lines."""

    header_start: int
    body_start: int
    body_end: int
    """Where the next clause (`elif` or `else`) starts, or the end of the statement's lines."""
    else_body_start: int | None
    """After the `else:` line, when the statement has an `else` block."""
    end: int


def _clauses(
    file: SourceFile, statement: ast.If, is_elif_of_statement: bool
) -> _Clauses:
    start_line = _line_of(file, file.start_offset(statement))
    if _indentation(file, file.start_offset(statement)).strip(" \t\f") != "":
        raise _layout_refusal(file, statement, "The statement does not start its line.")
    _, end = lines_of_statement(file, statement)
    body_start = file.line_start_offset(_header_end_line(file, statement) + 1)
    body_end = end
    else_body_start = None
    if statement.orelse and is_elif_of_statement:
        body_end = file.line_start_offset(
            _line_of(file, file.start_offset(statement.orelse[0]))
        )
    elif statement.orelse:
        else_line = _else_line(file, statement)
        body_end = file.line_start_offset(else_line)
        else_body_start = file.line_start_offset(else_line + 1)
    return _Clauses(
        file.line_start_offset(start_line), body_start, body_end, else_body_start, end
    )


def _clauses_of(file: SourceFile, statement: ast.If) -> _Clauses:
    has_elif = bool(statement.orelse) and _is_elif(file, statement.orelse[0], statement)
    return _clauses(file, statement, has_elif)


def _dedented(
    file: SourceFile, start: int, end: int, inner: str, outer: str, statement: ast.If
) -> str:
    """The lines, with indentation `inner` replaced by `outer`; lines that start inside a string are kept."""
    if not (inner.startswith(outer) and len(inner) > len(outer)):
        raise _layout_refusal(
            file, statement, "The block's indentation does not extend the statement's."
        )
    untouchable = string_continuation_lines(file.text)
    lines = []
    for number, line in enumerate(
        io.StringIO(file.text[start:end], newline=""), _line_of(file, start)
    ):
        if number not in untouchable and line.startswith(inner):
            line = outer + line[len(inner) :]
        lines.append(line)
    return "".join(lines)


def _if_replacement(
    file: SourceFile, statement: ast.If, condition_is_true: bool, block: list[ast.stmt]
) -> _Replacement:
    clauses = _clauses_of(file, statement)
    outer = _indentation(file, file.start_offset(statement))
    if condition_is_true:
        inner = _indentation(file, file.start_offset(statement.body[0]))
        text = _dedented(
            file, clauses.body_start, clauses.body_end, inner, outer, statement
        )
        removed = (
            (clauses.header_start, clauses.body_start),
            (clauses.body_end, clauses.end),
        )
        return _Replacement(
            clauses.header_start,
            clauses.end,
            _ending_like(file, clauses.end, text),
            removed,
        )
    if not statement.orelse:
        text = ""
        if len(block) == 1 and block is not file.tree.body:
            text = _ending_like(
                file, clauses.end, f"{outer}pass{newline_of(file.text)}"
            )
        return _Replacement(
            clauses.header_start,
            clauses.end,
            text,
            ((clauses.header_start, clauses.end),),
        )
    if clauses.else_body_start is None:
        elif_start = file.start_offset(statement.orelse[0])
        return _Replacement(
            clauses.header_start + len(outer),
            elif_start + len("elif"),
            "if",
            ((clauses.header_start, elif_start),),
        )
    inner = _indentation(file, file.start_offset(statement.orelse[0]))
    text = _dedented(
        file, clauses.else_body_start, clauses.end, inner, outer, statement
    )
    removed = ((clauses.header_start, clauses.else_body_start),)
    return _Replacement(
        clauses.header_start,
        clauses.end,
        _ending_like(file, clauses.end, text),
        removed,
    )


def _elif_replacement(
    file: SourceFile, statement: ast.If, condition_is_true: bool
) -> _Replacement:
    clauses = _clauses_of(file, statement)
    if condition_is_true:
        indentation = _indentation(file, file.start_offset(statement))
        else_line = f"{indentation}else:{newline_of(file.text)}"
        text = else_line + file.text[clauses.body_start : clauses.body_end]
        removed = (
            (clauses.header_start, clauses.body_start),
            (clauses.body_end, clauses.end),
        )
        return _Replacement(
            clauses.header_start,
            clauses.end,
            _ending_like(file, clauses.end, text),
            removed,
        )
    return _Replacement(
        clauses.header_start,
        clauses.body_end,
        "",
        ((clauses.header_start, clauses.body_end),),
    )


def _ending_like(file: SourceFile, end: int, text: str) -> str:
    """Without a final line break when the replaced text had none (the statement ends the file)."""
    if file.text[:end].endswith(("\n", "\r")):
        return text
    return text.rstrip("\r\n")


def _check_no_comment_is_removed(
    file: SourceFile, removed_spans: tuple[tuple[int, int], ...]
) -> None:
    try:
        tokens = list(
            tokenize.generate_tokens(io.StringIO(file.text, newline="").readline)
        )
    except (tokenize.TokenError, SyntaxError):
        raise RefusalError(
            RefusalCodes.FILE_NOT_PARSEABLE, "The file cannot be tokenized."
        ) from None
    for token in tokens:
        if token.type != tokenize.COMMENT:
            continue
        offset = file.line_start_offset(token.start[0]) + token.start[1]
        if any(start <= offset < end for start, end in removed_spans):
            raise RefusalError(
                SimplifyConstantConditionCodes.COMMENT_WOULD_BE_LOST,
                "A comment is on a line that would be removed: the header, `else:`, or the branch that does not run.",
                file.location_of_offsets(offset, offset + len(token.string)),
            )


def _scope_classification(symbol: symtable.Symbol) -> str:
    """How the compiler looks the name up; `is_global` is avoided, as it is wrong in functions named "top"."""
    if symbol.is_free():
        return "free"
    if symbol.is_declared_global():
        return "declared global"
    if symbol.is_local():
        return "local"
    return "implicit global"


def _same_lookup(is_module: bool, before: str, after: str) -> bool:
    """At module level a local and an implicit global are both looked up by name in the module's namespace."""
    module_level_names = {"local", "implicit global"}
    if is_module and before in module_level_names and after in module_level_names:
        return True
    return before == after


def _check_scopes_stay(file: SourceFile, new_text: str, dropped: list[ast.AST]) -> None:
    """Every name that is left is local, global, or free in the same scopes as before.

    Dropped code can be what makes a name local (an assignment, import, or `del`) or global (a `global`
    declaration), so removing it could change which variable the code that is left uses.
    """
    dropped_lines = set()
    for node in dropped:
        dropped_lines.update(range(node.lineno, node.end_lineno + 1))
    try:
        before = symtable.symtable(file.text, file.path, "exec")
        after = symtable.symtable(new_text, file.path, "exec")
    except SyntaxError as error:
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            f"The symbol table cannot be built: {error}",
        ) from None

    def refuse(message: str) -> RefusalError:
        return RefusalError(
            SimplifyConstantConditionCodes.DROPPED_CODE_CHANGES_SCOPES, message
        )

    def compare(old: symtable.SymbolTable, new: symtable.SymbolTable) -> None:
        if (old.get_type(), old.get_name()) != (new.get_type(), new.get_name()):
            raise refuse(
                f"The scope {old.get_name()} does not match {new.get_name()} after the change."
            )
        scope = f"the {old.get_type()} {old.get_name()}"
        if old.get_type() == "module":
            scope = "the module"
        for name in new.get_identifiers():
            try:
                old_symbol = old.lookup(name)
            except KeyError:
                raise refuse(
                    f"{name} appears in {scope} only after the change."
                ) from None
            old_classification = _scope_classification(old_symbol)
            new_classification = _scope_classification(new.lookup(name))
            if not _same_lookup(
                old.get_type() == "module", old_classification, new_classification
            ):
                raise refuse(
                    f"{name} in {scope} is {old_classification} only because of the dropped code; "
                    f"without it, it would be {new_classification}."
                )
        old_children = [
            child
            for child in old.get_children()
            if child.get_lineno() not in dropped_lines
        ]
        new_children = new.get_children()
        if len(old_children) != len(new_children):
            raise refuse(f"The scopes inside {scope} differ after the change.")
        for old_child, new_child in zip(old_children, new_children):
            compare(old_child, new_child)

    compare(before, after)


def _check_enclosing_code_stays(
    file: SourceFile, parents: dict[int, ast.AST], statement: ast.If, new_text: str
) -> None:
    """Dropped code can decide what kind of code an enclosing function or class body compiles to.

    A `yield` makes a function a generator even when it never runs. Zero-argument `super()` or `__class__` makes the
    class body create `__class__` (passed to the metaclass as `__classcell__`), and an annotation scope makes it
    create `__classdict__` (`__classdictcell__`).
    """
    old_codes = list(_code_objects(_compiled(file, file.text)))
    new_codes = list(_code_objects(_compiled(file, new_text)))
    node = parents.get(id(statement))
    while node is not None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            old_code = _code_of(old_codes, node)
            new_code = _code_of(new_codes, node)
            if isinstance(node, ast.ClassDef) and set(old_code.co_cellvars) != set(
                new_code.co_cellvars
            ):
                raise RefusalError(
                    SimplifyConstantConditionCodes.CLASS_CELL_WOULD_CHANGE,
                    f"The dropped code is what makes the class {node.name} create "
                    f"{', '.join(sorted(set(old_code.co_cellvars) - set(new_code.co_cellvars)))}, which its metaclass "
                    "receives.",
                    file.location_of_node(node),
                )
            old_kind = old_code.co_flags & _GENERATOR_AND_COROUTINE_FLAGS
            if (
                not isinstance(node, ast.ClassDef)
                and old_kind != new_code.co_flags & _GENERATOR_AND_COROUTINE_FLAGS
            ):
                raise RefusalError(
                    SimplifyConstantConditionCodes.FUNCTION_KIND_WOULD_CHANGE,
                    f"The dropped code has the only yield of {node.name}, so it would stop being a generator.",
                    file.location_of_node(node),
                )
        node = parents.get(id(node))


def _compiled(file: SourceFile, text: str) -> types.CodeType:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return compile(text, file.path, "exec", dont_inherit=True)


def _code_of(
    codes: list[types.CodeType],
    definition: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
) -> types.CodeType:
    """The code of a definition that starts before the edit, so its first line is the same before and after it."""
    first_line = min(
        [
            definition.lineno,
            *(decorator.lineno for decorator in definition.decorator_list),
        ]
    )
    found = [
        code
        for code in codes
        if code.co_name == definition.name and code.co_firstlineno == first_line
    ]
    if len(found) != 1:
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            f"The code of {definition.name} was not found exactly once.",
        )
    return found[0]


def _code_objects(code: types.CodeType) -> Iterator[types.CodeType]:
    yield code
    for constant in code.co_consts:
        if isinstance(constant, types.CodeType):
            yield from _code_objects(constant)


DESCRIPTOR = RefactoringDescriptor(
    name="simplify-constant-condition",
    help="replace an if or elif whose condition is made of literals with the branch that runs",
    location_kind=AtCursor(),
    request_class=SimplifyConstantConditionRequest,
    run=simplify_constant_condition,
)
