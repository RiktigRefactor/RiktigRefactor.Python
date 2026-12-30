"""Whether dropping code that never runs, or does nothing, changes how the code that is left compiles, for Simplify Constant
Condition and Remove Empty Conditional.
"""

from __future__ import annotations

import ast
import types
import warnings
from collections.abc import Iterator, Sequence

from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.target_python import CompiledScope, DoesNotCompileError, Target
from riktigrefactor.workspace import SourceFile


class DroppedCodeCodes:
    """The refusal codes for code that cannot be dropped (see refusal-codes.md)."""

    DROPPED_CODE_CHANGES_SCOPES = "dropped-code-changes-scopes"
    FUNCTION_KIND_WOULD_CHANGE = "function-kind-would-change"
    CLASS_CELL_WOULD_CHANGE = "class-cell-would-change"
    DROPPED_ANNOTATION = "dropped-annotation"
    DOCSTRING_WOULD_CHANGE = "docstring-would-change"


_GENERATOR_AND_COROUTINE_FLAGS = 0x20 | 0x80 | 0x100 | 0x200
"""CO_GENERATOR, CO_COROUTINE, CO_ITERABLE_COROUTINE, and CO_ASYNC_GENERATOR (see the `inspect` module)."""


def check_docstring_stays(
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
            DroppedCodeCodes.DOCSTRING_WOULD_CHANGE,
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


def _nodes_of_the_same_scope(nodes: Sequence[ast.AST]) -> Iterator[ast.AST]:
    """The nodes and their descendants, without the bodies of nested functions and classes."""
    for node in nodes:
        yield node
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            continue
        yield from _nodes_of_the_same_scope(list(ast.iter_child_nodes(node)))


def check_no_annotation_is_dropped(
    file: SourceFile,
    parents: dict[int, ast.AST],
    statement: ast.If,
    dropped: Sequence[ast.AST],
) -> None:
    """A module or class body that holds an annotation has its annotations set up, even when the annotation never runs."""
    if isinstance(
        _scope_owner(parents, statement), (ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        return
    for node in _nodes_of_the_same_scope(dropped):
        if isinstance(node, ast.AnnAssign):
            raise RefusalError(
                DroppedCodeCodes.DROPPED_ANNOTATION,
                "The dropped code has an annotated assignment outside a function; its presence alone sets up the "
                "annotations of the module or class.",
                file.location_of_node(node),
            )


def _same_lookup(is_module: bool, before: str, after: str) -> bool:
    """At module level a local and an implicit global are both looked up by name in the module's namespace."""
    module_level_names = {"local", "implicit global"}
    if is_module and before in module_level_names and after in module_level_names:
        return True
    return before == after


def check_scopes_stay(
    target: Target, file: SourceFile, new_text: str, dropped: Sequence[ast.AST]
) -> None:
    """Every name that is left is local, global, or free in the same scopes as before.

    Dropped code can be what makes a name local (an assignment, import, or `del`) or global (a `global`
    declaration), so removing it could change which variable the code that is left uses.
    """
    dropped_lines: set[int] = set()
    for node in dropped:
        dropped_lines.update(range(node.lineno, node.end_lineno + 1))
    try:
        before = target.module_scope(file.path, file.text)
        after = target.module_scope(file.path, new_text)
    except DoesNotCompileError as error:
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            f"The symbol table cannot be built: {error}",
        ) from None

    def refuse(message: str) -> RefusalError:
        return RefusalError(DroppedCodeCodes.DROPPED_CODE_CHANGES_SCOPES, message)

    def compare(old: CompiledScope, new: CompiledScope) -> None:
        if (old.kind, old.name) != (new.kind, new.name):
            raise refuse(
                f"The scope {old.name} does not match {new.name} after the change."
            )
        scope = f"the {old.kind} {old.name}"
        if old.kind == "module":
            scope = "the module"
        for name, new_classification in new.names.items():
            if name not in old.names:
                raise refuse(f"{name} appears in {scope} only after the change.")
            old_classification = old.names[name]
            if not _same_lookup(
                old.kind == "module", old_classification, new_classification
            ):
                raise refuse(
                    f"{name} in {scope} is {old_classification} only because of the dropped code; "
                    f"without it, it would be {new_classification}."
                )
        old_children = [
            child for child in old.children if child.line not in dropped_lines
        ]
        new_children = new.children
        if len(old_children) != len(new_children):
            raise refuse(f"The scopes inside {scope} differ after the change.")
        for old_child, new_child in zip(old_children, new_children):
            compare(old_child, new_child)

    compare(before, after)


def check_enclosing_code_stays(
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
                    DroppedCodeCodes.CLASS_CELL_WOULD_CHANGE,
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
                    DroppedCodeCodes.FUNCTION_KIND_WOULD_CHANGE,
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
