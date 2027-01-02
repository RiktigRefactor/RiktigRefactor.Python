"""Whether particular code, such as the body of a function, may call one of the functions that `uses_of` finds, also one
that a variable or an attribute holds there.
"""

from __future__ import annotations

import ast

from riktigrefactor.compared_strings import is_only_compared, reads_of
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.semantics import (
    BINDING_ROLES,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
)
from riktigrefactor.strings_as_types import is_in_a_type_hint
from riktigrefactor.uses_of_paths import (
    BUILTINS_THAT_KEEP_NO_ARGUMENT,
    SuspectPaths,
    Use,
)
from riktigrefactor.workspace import SourceFile

_BUILTINS_THAT_ONLY_LOOK = BUILTINS_THAT_KEEP_NO_ARGUMENT | {
    "builtins.callable",
    "builtins.issubclass",
    "builtins.len",
}
"""They do not call an argument, and nothing that they give has it."""


def uses_at(
    context: AnalyzedWorkspace, node: ast.AST, suspects: SuspectPaths
) -> list[Use]:
    """The functions that the node may be."""
    key = ("uses-by-node", suspects)
    uses_by_node: dict[int, list[Use]] | None = context.cache.get(key)
    if uses_by_node is None:
        uses_by_node = context.cache[key] = {}
        for use in context.bindings.meanings.uses_of(suspects):
            uses_by_node.setdefault(id(use.node), []).append(use)
    return uses_by_node.get(id(node), [])


def suspect_used_by(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST, suspects: SuspectPaths
) -> str | None:
    """What the node, without those in it, uses of the suspects, for a message: it is one of them, or it calls what may
    hold one because the workspace stores one somewhere, as `other = vars` does. It may end with a comma, as
    `Use.description` does.
    """
    for use in uses_at(context, node, suspects):
        if use.call is not None or (is_stored(use) and not use.is_of_its_module):
            return use.description
    if isinstance(node, ast.Call):
        stored = stored_suspect_that_it_may_call(context, file, node, suspects)
        if stored is not None:
            name = stored.description.rstrip(",")
            return f"{file.text_of(node.func)}, which may be {name},"
    return None


def is_stored(use: Use) -> bool:
    """`other = vars`, but not a string that names it, as in `mock.patch("builtins.vars")`."""
    return (
        use.call is None
        and not use.is_of_an_unknown_object
        and not isinstance(use.node, ast.Constant)
    )


def _may_be_stored(context: AnalyzedWorkspace, use: Use) -> bool:
    """Not a base class, a type hint, or an operand of `in` or `==`."""
    if not is_stored(use) or not isinstance(use.node, ast.expr):
        return is_stored(use)
    parent = context.parents.of(use.file, use.node)
    if isinstance(parent, ast.ClassDef) and use.node in parent.bases:
        return False
    return not (
        _is_given_only_to_look_at(context, use.file, use.node)
        or is_in_a_type_hint(context, use.file, use.node)
        or is_only_compared(context, use.file, use.node)
    )


def _is_given_only_to_look_at(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> bool:
    """`isinstance(x, Enum)`, also in a tuple."""
    child: ast.AST = node
    parent = context.parents.of(file, node)
    while isinstance(parent, ast.Tuple):
        child, parent = parent, context.parents.of(file, parent)
    return (
        isinstance(parent, ast.Call)
        and child is not parent.func
        and _only_looks_at_its_arguments(context, file, parent)
    )


def _only_looks_at_its_arguments(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call
) -> bool:
    called = context.bindings.meanings.of_expression(file, call.func).certain
    return (
        called is not None
        and called.kind is SymbolKind.BUILTIN
        and f"builtins.{called.name}" in _BUILTINS_THAT_ONLY_LOOK
    )


def stored_suspect_that_it_may_call(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call, suspects: SuspectPaths
) -> Use | None:
    """Where the workspace uses one of the suspects without calling it, when the call may call what holds it then."""
    return next(
        (
            use
            for use in context.bindings.meanings.uses_of(suspects)
            if _may_be_stored(context, use)
            and _may_call_what_holds(context, file, call.func, use)
        ),
        None,
    )


def _may_call_what_holds(
    context: AnalyzedWorkspace, file: SourceFile, called: ast.expr, use: Use
) -> bool:
    attribute = called.attr if isinstance(called, ast.Attribute) else None
    if use.is_of_its_module:
        return attribute == use.path.rpartition(".")[2]
    meaning = context.bindings.meanings.of_expression(file, called)
    variable = _only_holder(context, use)
    if variable is not None and isinstance(called, (ast.Name, ast.Attribute)):
        return variable in meaning.possible or (
            meaning.is_open and attribute == variable.name
        )
    if meaning.possible:
        return any(_is_a_variable(context, symbol) for symbol in meaning.possible)
    return attribute is None or attribute in _names_of_values(context)


def _only_holder(context: AnalyzedWorkspace, use: Use) -> Symbol | None:
    """`other` of `other = vars` or `def f(other=vars)`, when the program only calls `other`, so that nothing else can get
    the function.
    """
    target = _assigned_from(context.parents.of(use.file, use.node), use.node)
    if target is None or context.bindings.meanings.may_be_passed_on(
        use.file.module_key
    ):
        return None
    module = context.bindings.module_of_file(use.file.path)
    occurrences = module.occurrences_of_node(target)
    if len(occurrences) != 1 or occurrences[0].scope.kind is ScopeKind.CLASS:
        return None
    variable = occurrences[0].symbol
    for read in reads_of(context, variable):
        parent = context.parents.of(context.file(read.file), read.node)
        if not (isinstance(parent, ast.Call) and parent.func is read.node):
            return None
    return variable


def _assigned_from(parent: ast.AST | None, value: ast.AST) -> ast.AST | None:
    if isinstance(parent, ast.Assign) and len(parent.targets) == 1:
        target = parent.targets[0]
        return target if isinstance(target, ast.Name) else None
    if isinstance(parent, ast.arguments):
        positional = [*parent.posonlyargs, *parent.args]
        with_defaults = [
            *zip(reversed(positional), reversed(parent.defaults)),
            *zip(parent.kwonlyargs, parent.kw_defaults),
        ]
        return next(arg for arg, default in with_defaults if default is value)
    return None


def _is_a_variable(context: AnalyzedWorkspace, symbol: Symbol) -> bool:
    """Not a definition, or a function from outside the workspace."""
    return symbol.kind is SymbolKind.BINDING and any(
        binding.role is not OccurrenceRole.DEFINITION
        for binding in context.bindings.binding_occurrences_of(symbol)
    )


def _names_of_values(context: AnalyzedWorkspace) -> set[str]:
    """Each name that the workspace gives a value in another way than by defining a function or a class."""
    key = "names-of-values"
    names: set[str] | None = context.cache.get(key)
    if names is None:
        names = {
            occurrence.source_name
            for occurrence in context.bindings.occurrences
            if occurrence.role in BINDING_ROLES
            and occurrence.role is not OccurrenceRole.DEFINITION
        }
        strings = []
        for file in context.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.Attribute):
                    if not isinstance(node.ctx, ast.Load):
                        names.add(node.attr)
                elif isinstance(node, ast.keyword):
                    names.add(node.arg or "")
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    strings.append(node.value)
        names |= words_in_text("\n".join(strings))
        context.cache[key] = names
    return names
