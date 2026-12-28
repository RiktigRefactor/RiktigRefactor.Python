"""Reorder Parameters: changes the order of a function's parameters, and updates every call.

See docs/reorder-parameters.md. Each call takes the first of these forms that is safe:
  1. The positional arguments change places, when the order in which they are evaluated cannot matter.
  2. They keep their order, and those from the first one that moved on are passed by keyword.
  3. They change places anyway, with a warning, when `allowEvaluationOrderChanges` is given.
Otherwise the refactoring is refused, with a reason for every such call.
"""

from __future__ import annotations

import argparse
import ast
import copy
import keyword
import re
import warnings
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Union

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.imports_of_another_file import ambiguous_imports, files_led_through
from riktigrefactor.independent_expressions import IndependentExpressions
from riktigrefactor.module_import_effects import (
    imports_that_may_reach_by_another_module_name,
    names_of_submodules,
    names_the_file_may_be_imported_as,
)
from riktigrefactor.names_in_build_files import build_file_mentioning, module_spelling
from riktigrefactor.names_in_strings import (
    NameInText,
    doctests_naming,
    find_code_in_strings_naming,
    find_strings_naming_globals,
)
from riktigrefactor.names_of_test_frameworks import role_of_a_module_global
from riktigrefactor.names_set_from_outside import (
    may_be_a_builtin,
    why_global_may_be_unbound,
)
from riktigrefactor.protocol import (
    ALLOW_EVALUATION_ORDER_CHANGES_OPTION,
    PARAMETERS_OPTION,
    Location,
    Reason,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Refused,
    ReorderParametersRequest,
    Result,
    Success,
    experimental_refactoring,
    parameters_in_new_order_from,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.rename import (
    _all_calls_of_function_if_known,
    _WhyCallsAreNotTraced,
    end_of_closing_parentheses_and_comments,
    workspace_imports_main,
)
from riktigrefactor.rename_allow_list import syntax_not_understood_in
from riktigrefactor.reordered_lists import (
    ListItem,
    NestedReplacements,
    ReorderedList,
    end_with_closing_parentheses,
    significant_characters,
)
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
    is_dunder_name,
)
from riktigrefactor.strict_zip import zip_strict
from riktigrefactor.verification import verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace


class ReorderParametersCodes:
    """The refusal codes of Reorder Parameters (see refusal-codes.md)."""

    INVALID_ORDER = "invalid-order"
    NOT_A_FUNCTION = "not-a-function"
    FUNCTION_NOT_REORDERABLE = "function-not-reorderable"
    CALLS_NOT_TRACED = "calls-not-traced"
    CALL_NOT_ANALYZABLE = "call-not-analyzable"
    EVALUATION_ORDER = "evaluation-order"
    FUNCTION_MAY_BE_UNBOUND = "function-may-be-unbound"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"
    SYNTAX_NOT_SUPPORTED = "syntax-not-supported"


_Codes = ReorderParametersCodes
EVALUATION_ORDER_CHANGED_WARNING = "evaluation-order-changed"
COMMENT_NOT_MOVED_WARNING = "comment-not-moved"
_FunctionNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]
_TYPES_EVALUATED_LATER = {"TypeAlias", "TypeVar", "ParamSpec", "TypeVarTuple"}
_TYPE_COMMENT_OF_SIGNATURE = re.compile(r"#\s*type:\s*\((?!\s*\.\.\.)")


@dataclass(frozen=True)
class _Function:
    file: SourceFile
    node: _FunctionNode
    symbol: Symbol


@dataclass(frozen=True)
class _Signature:
    """The names of the parameters, in the order of the declaration."""

    positional_only: tuple[str, ...]
    positional_or_keyword: tuple[str, ...]
    var_positional: str | None
    keyword_only: tuple[str, ...]
    var_keyword: str | None
    with_default: frozenset[str]

    @staticmethod
    def of(arguments: ast.arguments) -> _Signature:
        return _Signature(
            tuple(p.arg for p in arguments.posonlyargs),
            tuple(p.arg for p in arguments.args),
            arguments.vararg.arg if arguments.vararg is not None else None,
            tuple(p.arg for p in arguments.kwonlyargs),
            arguments.kwarg.arg if arguments.kwarg is not None else None,
            frozenset(
                parameter.arg
                for parameter, default in _parameters_with_defaults(arguments)
                if default is not None
            ),
        )

    @property
    def positional(self) -> tuple[str, ...]:
        return self.positional_only + self.positional_or_keyword

    @property
    def names(self) -> tuple[str, ...]:
        var_positional = () if self.var_positional is None else (self.var_positional,)
        var_keyword = () if self.var_keyword is None else (self.var_keyword,)
        return self.positional + var_positional + self.keyword_only + var_keyword

    def reordered(self, names: Sequence[str]) -> _Signature:
        """Each parameter stays in its part of the declaration."""
        place = {name: index for index, name in enumerate(names)}
        return _Signature(
            tuple(sorted(self.positional_only, key=place.__getitem__)),
            tuple(sorted(self.positional_or_keyword, key=place.__getitem__)),
            self.var_positional,
            tuple(sorted(self.keyword_only, key=place.__getitem__)),
            self.var_keyword,
            self.with_default,
        )


def _parameters_with_defaults(
    arguments: ast.arguments,
) -> list[tuple[ast.arg, ast.expr | None]]:
    """All of them, in the order of the declaration."""
    positional = [*arguments.posonlyargs, *arguments.args]
    without_default = len(positional) - len(arguments.defaults)
    return [
        *zip(positional, [*[None] * without_default, *arguments.defaults]),
        *([(arguments.vararg, None)] if arguments.vararg is not None else []),
        *zip(arguments.kwonlyargs, arguments.kw_defaults),
        *([(arguments.kwarg, None)] if arguments.kwarg is not None else []),
    ]


@dataclass(frozen=True)
class _CallPlan:
    file: SourceFile
    call: ast.Call
    new_order: tuple[int, ...]
    """For each place among the positional arguments, the index of the argument that comes there."""
    names: dict[int, str]
    """The name to write before the positional argument at an index."""
    changes_evaluation_order: bool = False

    @property
    def location(self) -> Location:
        return self.file.location_of_node(self.call)


@experimental_refactoring
def reorder_parameters(
    request: ReorderParametersRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    for file in workspace.files.values():
        unknown = syntax_not_understood_in(file.tree)
        if unknown is not None:
            raise RefusalError(
                _Codes.SYNTAX_NOT_SUPPORTED,
                f"{file.path} contains syntax that Reorder Parameters does not know: {type(unknown).__name__}.",
            )
    function = _function_at_cursor(context, request)
    old = _Signature.of(function.node.args)
    new = _new_signature(function, old, request.parameters)
    calls = _every_call(context, function)
    for call_file, call in calls:
        _check_text_of_call_is_not_visible(context, call_file, call)
    _check_function(context, function)
    expressions = IndependentExpressions(context)
    _check_order_inside_the_declaration(function, new, expressions)

    plans: list[_CallPlan] = []
    blocking: list[Reason] = []
    for call_file, call in calls:
        plan = _plan_call(call_file, call, old, new, expressions, request)
        if isinstance(plan, Reason):
            blocking.append(plan)
        else:
            plans.append(plan)
    if blocking:
        return Refused(workspace.root_text, tuple(blocking))

    lists = [
        _reordered_parameters(function, new),
        *(_reordered_arguments(p) for p in plans if p.call.args),
    ]
    edits = sorted(
        (
            workspace.edit(file.path, start, end, new_text)
            for file, start, end, new_text in NestedReplacements(lists).replacements()
        ),
        key=lambda edit: (edit.file, edit.start),
    )
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _ArgumentCheck(workspace, new_workspace, function, old, new, plans).run()
    return Success(
        workspace.root_text,
        tuple(edits),
        (
            *_warnings_of_calls(plans),
            *_warnings_of_comments(lists),
            *warnings_about(
                context,
                function.symbol,
                "would still pass its arguments in the old order",
            ),
        ),
    )


def _warnings_of_calls(plans: list[_CallPlan]) -> Iterator[RefactoringWarning]:
    for plan in plans:
        if plan.changes_evaluation_order:
            yield RefactoringWarning(
                EVALUATION_ORDER_CHANGED_WARNING,
                "The arguments of this call are now evaluated in another order, which can change behavior.",
                plan.location,
            )


def _warnings_of_comments(
    lists: list[ReorderedList],
) -> Iterator[RefactoringWarning]:
    for one in lists:
        if one.comments_stay:
            yield RefactoringWarning(
                COMMENT_NOT_MOVED_WARNING,
                "A comment here may be about an argument or a parameter that is now in another place.",
                one.file.location_of_offsets(one.start, one.end),
            )


# ---- the function ------------------------------------------------------------------------------------------


def _function_at_cursor(
    context: AnalyzedWorkspace, request: ReorderParametersRequest
) -> _Function:
    file = context.workspace.file(request.file)
    bindings = context.bindings
    at_cursor = bindings.occurrences_at_cursor(
        file.path, file.offset_of_position(request.position)
    )
    if not at_cursor:
        raise RefusalError(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    for occurrence in at_cursor:
        origin = bindings.origin_of(occurrence.symbol)
        definitions = bindings.binding_occurrences_of(origin)
        functions = [
            definition
            for definition in definitions
            if isinstance(definition.node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and definition.role is OccurrenceRole.DEFINITION
        ]
        if functions and len(definitions) > 1:
            other = next(d for d in definitions if d is not functions[0])
            raise RefusalError(
                _Codes.CALLS_NOT_TRACED,
                f"{origin.name} is bound more than once, so which function a call runs is not known.",
                context.file(other.file).location_of_offsets(
                    other.start_offset, other.end_offset
                ),
            )
        if functions and origin.scope and origin.scope[-1].kind is ScopeKind.CLASS:
            raise RefusalError(
                _Codes.CALLS_NOT_TRACED,
                f"{origin.name} is a method, and which method a call through an attribute runs is not known.",
                context.file(functions[0].file).location_of_node(functions[0].node),
            )
        if functions:
            return _Function(context.file(functions[0].file), functions[0].node, origin)
    raise RefusalError(
        _Codes.NOT_A_FUNCTION,
        "The cursor is not on the name of a function that the workspace defines with def.",
        file.location_of_offsets(at_cursor[0].start_offset, at_cursor[0].end_offset),
    )


def _new_signature(
    function: _Function, old: _Signature, names: Sequence[str]
) -> _Signature:
    location = function.file.location_of_node(function.node)

    def invalid(why: str) -> RefusalError:
        return RefusalError(_Codes.INVALID_ORDER, why, location)

    for index, name in enumerate(names):
        if name not in old.names:
            raise invalid(f"{function.node.name} has no parameter {name}.")
        if name in names[:index]:
            raise invalid(f"The parameter {name} is named twice.")
    missing = [name for name in old.names if name not in names]
    if missing:
        raise invalid(
            f"The parameter {missing[0]} is missing: name every parameter, in the new order."
        )
    if tuple(names) == old.names:
        raise invalid("The parameters are already in this order.")
    new = old.reordered(names)
    if new.names != tuple(names):
        raise invalid(
            "A parameter would move to the other side of /, *, or *args, or after **kwargs."
        )
    has_default = [name in new.with_default for name in new.positional]
    if has_default != sorted(has_default):
        name = new.positional[has_default.index(True) + 1 :][
            has_default[has_default.index(True) + 1 :].index(False)
        ]
        raise invalid(
            f"The parameter {name} has no default value, so it cannot come after one that has."
        )
    return new


def _check_function(context: AnalyzedWorkspace, function: _Function) -> None:
    """Refuses what depends on the order of the parameters, or may call the function, besides the calls that were found."""
    node, file, symbol = function.node, function.file, function.symbol
    location = file.location_of_node(node)
    parameters = [
        occurrence.symbol
        for parameter, _ in _parameters_with_defaults(node.args)
        for occurrence in context.bindings.module_of_file(
            file.path
        ).occurrences_of_node(parameter)
    ]
    names = names_of_function(context, symbol)
    for _, description, where in find_dynamic_access(
        context, [*names, *parameters], follows_star_imports=True
    ):
        raise RefusalError(
            _Codes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may use {node.name} by its spelling, or see the order of its parameters.",
            where,
        )
    global_names = sorted(
        (name for name in names if name.is_module_global),
        key=lambda name: (name.module, name.name),
    )
    check_no_text_names(context, node.name, names)
    for name in global_names:
        _check_global(context, name, location)
    if global_names and workspace_imports_main(context):
        raise RefusalError(
            _Codes.CALLS_NOT_TRACED,
            f"A file imports __main__, through which it may call {node.name}.",
            location,
        )
    _check_imports_mean_the_file(context, function)
    header = file.text[file.start_offset(node) : file.start_offset(node.body[0])]
    if _TYPE_COMMENT_OF_SIGNATURE.search(header):
        raise RefusalError(
            _Codes.FUNCTION_NOT_REORDERABLE,
            "A type comment gives the types of the parameters in their order.",
            location,
        )


def check_no_text_names(
    context: AnalyzedWorkspace, function: str, names: set[Symbol]
) -> None:
    """Refuses when a string, a doctest, or data for `pickle` may name the function, by one of the names that it has in
    the workspace.
    """
    global_names = sorted(
        (name for name in names if name.is_module_global),
        key=lambda name: (name.module, name.name),
    )
    spellings = {name.name for name in global_names}
    for found in (
        *find_strings_naming_globals(context, global_names),
        *find_code_in_strings_naming(context, spellings),
        *doctests_naming(context, spellings),
        *_strings_that_may_call(context, names),
    ):
        raise RefusalError(
            _Codes.DYNAMIC_ACCESS_POSSIBLE,
            f"{found.description} may name {function}, and text is not changed.",
            found.location,
        )


def names_of_function(context: AnalyzedWorkspace, function: Symbol) -> set[Symbol]:
    """Where the workspace defines it, and where an import binds it."""
    return {
        use.symbol
        for use in context.bindings.occurrences_with_origin(function)
        if use.symbol.kind is SymbolKind.BINDING
    }


def _strings_that_may_call(
    context: AnalyzedWorkspace, symbols: set[Symbol]
) -> Iterator[NameInText]:
    """A string with a call, such as `"quote(1, 2)"`, which `typing.get_type_hints` can run where it is an annotation;
    and data of `pickle`, which spells the module and the name of a function that loading it calls.
    """
    names = {symbol.name for symbol in symbols}
    any_name = "|".join(map(re.escape, sorted(names)))
    pickled_as_text = re.compile(rf"c.*\n(?:{any_name})\n")
    pickled = [
        re.compile(
            rf"(?:{re.escape(module)}|__main__)(?![\w.]).*(?<!\w){re.escape(symbol.name)}(?!\w)",
            re.DOTALL,
        )
        for symbol in symbols
        for module in names_the_file_may_be_imported_as(
            context.bindings.modules[symbol.module].file
        )
    ]
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if not isinstance(node, ast.Constant):
                continue
            may_call = False
            if isinstance(node.value, bytes):
                text = node.value.decode("latin-1")
                may_call = any(pattern.search(text) for pattern in pickled)
            elif isinstance(node.value, str):
                may_call = _is_code_calling(node.value, names) or (
                    pickled_as_text.search(node.value) is not None
                )
            if may_call:
                yield NameInText(
                    f"the string {file.text_of(node)} in {file.path}",
                    file.location_of_node(node),
                )


def _is_code_calling(text: str, names: set[str]) -> bool:
    if "(" not in text or not any(name in text for name in names):
        return False
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text.strip())
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    return any(
        isinstance(node, ast.Call)
        and (node.args or node.keywords)
        and getattr(node.func, "id", getattr(node.func, "attr", None)) in names
        for node in ast.walk(tree)
    )


def _check_global(
    context: AnalyzedWorkspace, symbol: Symbol, location: Location
) -> None:
    """A module-level name of the function, where it is defined or where an import binds it."""
    module = context.bindings.modules[symbol.module]
    name = symbol.name
    if is_dunder_name(name):
        raise RefusalError(
            RefusalCodes.RUNTIME_PROTOCOL_NAME,
            f"{name} is a dunder name, which Python may look up and call.",
            location,
        )
    role = role_of_a_module_global(name)
    if role is not None:
        raise RefusalError(RefusalCodes.RUNTIME_PROTOCOL_NAME, f"{role}.", location)
    build_file = build_file_mentioning(
        context.workspace.build_files, name, module_spelling(module.file)
    )
    if build_file is not None:
        raise RefusalError(
            RefusalCodes.RUNTIME_PROTOCOL_NAME,
            f"{build_file.path} mentions {name} and its module, so something may call it by its name.",
            build_file.location_of(name),
        )
    if module.has_module_getattr or name in names_of_submodules(
        context.workspace, module.file
    ):
        raise RefusalError(
            _Codes.FUNCTION_MAY_BE_UNBOUND,
            f"{name} of {module.file.path} may be something else at another time, which __getattr__ of the module "
            "gives, or which is a submodule of that name.",
            location,
        )
    for other, statement in imports_that_may_reach_by_another_module_name(
        context.workspace, module.file, name
    ):
        raise RefusalError(
            RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
            f"This import may reach {name} of {module.file.path} by another module name.",
            other.location_of_node(statement),
        )
    if may_be_a_builtin(context, name):
        why = why_global_may_be_unbound(context, symbol)
        if why is not None:
            raise RefusalError(
                _Codes.FUNCTION_MAY_BE_UNBOUND,
                f"{name} is also a builtin, which a call runs while the global is unbound; {why}.",
                location,
            )


def _check_imports_mean_the_file(
    context: AnalyzedWorkspace, function: _Function
) -> None:
    ambiguous = ambiguous_imports(context)
    if not ambiguous:
        return
    files = files_led_through(
        context, context.bindings.occurrences_with_origin(function.symbol)
    )
    files.add(function.file.path)
    for found in ambiguous:
        if found.file.path in files or found.other.path in files:
            raise RefusalError(
                RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                f"This import may mean {found.file.path}, or {found.other.path} {found.when}.",
                found.importer.location_of_node(found.statement),
            )


def _check_order_inside_the_declaration(
    function: _Function, new: _Signature, expressions: IndependentExpressions
) -> None:
    """Defaults, and annotations where they are evaluated, run in the order of the parameters when the def runs."""
    place = {name: index for index, name in enumerate(new.names)}
    parameters = _parameters_with_defaults(function.node.args)
    has_postponed_annotations = any(
        isinstance(statement, ast.ImportFrom)
        and statement.module == "__future__"
        and any(alias.name == "annotations" for alias in statement.names)
        for statement in function.file.tree.body
    )
    for (first, first_default), (second, second_default) in combinations(parameters, 2):
        if place[first.arg] < place[second.arg]:
            continue
        what = None
        if (
            first_default is not None
            and second_default is not None
            and not expressions.are_independent(
                function.file, first_default, second_default
            )
        ):
            what = "default values"
        elif (
            not has_postponed_annotations
            and first.annotation is not None
            and second.annotation is not None
            and not expressions.are_independent_annotations(
                function.file, first.annotation, second.annotation
            )
        ):
            what = "annotations"
        if what is not None:
            raise RefusalError(
                _Codes.EVALUATION_ORDER,
                f"The {what} of {first.arg} and {second.arg} are evaluated in the order of the parameters when the def "
                "runs, and that order may matter.",
                function.file.location_of_node(second),
            )


# ---- the calls ---------------------------------------------------------------------------------------------


def _every_call(
    context: AnalyzedWorkspace, function: _Function
) -> list[tuple[SourceFile, ast.Call]]:
    calls = _all_calls_of_function_if_known(context, function.node)
    if isinstance(calls, _WhyCallsAreNotTraced):
        raise RefusalError(
            _Codes.CALLS_NOT_TRACED,
            f"Not every call of {function.node.name} can be found, because {calls.description}.",
            calls.location or function.file.location_of_node(function.node),
        )
    return calls


def _check_text_of_call_is_not_visible(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call
) -> None:
    """An f-string with `=`, a template string, and a postponed annotation keep the source text of the call."""
    node: ast.AST = call
    parent = context.parents.of(file, node)
    while parent is not None:
        why = None
        if isinstance(parent, ast.FormattedValue) and parent.value is node:
            after = end_of_closing_parentheses_and_comments(
                file.text, file.end_offset(node)
            )
            if file.text.startswith("=", after):
                why = "an f-string with ="
        elif isinstance(parent, newer_syntax.Interpolation) and parent.value is node:
            why = "a template string"
        elif (
            node is getattr(parent, "annotation", None)
            or node is getattr(parent, "returns", None)
            or type(parent).__name__ in _TYPES_EVALUATED_LATER
        ):
            why = "an annotation or a type"
        if why is not None:
            raise RefusalError(
                _Codes.CALL_NOT_ANALYZABLE,
                f"The call is in {why}, where the program can see its source text.",
                file.location_of_node(call),
            )
        node, parent = parent, context.parents.of(file, parent)


def _bound_arguments(
    call: ast.Call, signature: _Signature
) -> tuple[list[tuple[str, ast.expr]] | None, str]:
    """Each argument, in the order written, with the parameter it fills; or None, and why the call does not bind.

    What `*args` collects has the name `*0`, `*1`, and so on, and what `**kwargs` collects the name `**key`.
    """
    if any(isinstance(argument, ast.Starred) for argument in call.args) or any(
        argument.arg is None for argument in call.keywords
    ):
        return None, "The call unpacks arguments with * or **."
    positional = signature.positional
    if len(call.args) > len(positional) and signature.var_positional is None:
        return None, "The call passes too many arguments, so it raises."
    collected = (f"*{index}" for index in range(len(call.args)))
    bound = [
        (name, argument) for name, argument in zip([*positional, *collected], call.args)
    ]
    by_keyword = {*signature.positional_or_keyword, *signature.keyword_only}
    filled = {name for name, _ in bound}
    for argument in call.keywords:
        name = str(argument.arg)
        if name not in by_keyword:
            if signature.var_keyword is None:
                return (
                    None,
                    f"The function does not accept {name}=, so the call raises.",
                )
            name = f"**{name}"
        if name in filled:
            return None, f"The call passes {argument.arg} twice, so it raises."
        filled.add(name)
        bound.append((name, argument.value))
    for name in (*positional, *signature.keyword_only):
        if name not in filled and name not in signature.with_default:
            return None, f"The call does not pass {name}, so it raises."
    return bound, ""


def _plan_call(
    file: SourceFile,
    call: ast.Call,
    old: _Signature,
    new: _Signature,
    expressions: IndependentExpressions,
    request: ReorderParametersRequest,
) -> _CallPlan | Reason:
    location = file.location_of_node(call)
    bound, why_not = _bound_arguments(call, old)
    if bound is None:
        return Reason(_Codes.CALL_NOT_ANALYZABLE, why_not, location)
    mangled = [k.arg for k in call.keywords if _would_be_mangled(str(k.arg))]
    if mangled:
        return Reason(
            _Codes.CALL_NOT_ANALYZABLE,
            f"{mangled[0]}= is a private name, which Python changes in a class.",
            location,
        )
    count = len(call.args)
    unchanged = tuple(range(count))
    parameters = [name for name, _ in bound[:count]]
    collected = parameters[len(old.positional) :]
    in_new_order = [*new.positional[: count - len(collected)], *collected]
    if parameters == in_new_order:
        return _CallPlan(file, call, unchanged, {})

    new_order = None
    dependent = None
    if set(parameters) == set(in_new_order):
        new_order = tuple(parameters.index(name) for name in in_new_order)
        dependent = _dependent_arguments(file, call, new_order, expressions)
        if dependent is None:
            return _CallPlan(file, call, new_order, {})

    first_moved = next(
        index for index in range(count) if parameters[index] != in_new_order[index]
    )
    names = {index: parameters[index] for index in range(first_moved, count)}
    why_not_nameable = _why_not_nameable(names.values(), old)
    if why_not_nameable is None:
        return _CallPlan(file, call, unchanged, names)

    if new_order is None:
        return Reason(
            _Codes.EVALUATION_ORDER,
            f"The call leaves out a parameter that would come before one that it passes, and {why_not_nameable}.",
            location,
            "Pass every argument in this call.",
        )
    if request.allow_evaluation_order_changes:
        return _CallPlan(file, call, new_order, {}, changes_evaluation_order=True)
    assert dependent is not None
    first, second = (file.text_of(argument) for argument in dependent)
    return Reason(
        _Codes.EVALUATION_ORDER,
        f"The order in which {first} and {second} are evaluated may matter, and {why_not_nameable}.",
        location,
        "Extract the arguments into variables first (Extract Variable), or set the option "
        f"{ALLOW_EVALUATION_ORDER_CHANGES_OPTION} (--allow-evaluation-order-changes), which can change behavior.",
    )


def _dependent_arguments(
    file: SourceFile,
    call: ast.Call,
    new_order: Sequence[int],
    expressions: IndependentExpressions,
) -> tuple[ast.expr, ast.expr] | None:
    """Two arguments whose relative order changes, and may matter."""
    for later, earlier in combinations(new_order, 2):
        if earlier < later and not expressions.are_independent(
            file, call.args[earlier], call.args[later]
        ):
            return call.args[earlier], call.args[later]
    return None


def _would_be_mangled(name: str) -> bool:
    return name.startswith("__") and not name.endswith("__")


def _why_not_nameable(names: Iterable[str], signature: _Signature) -> str | None:
    for name in names:
        if name in signature.positional_only:
            return f"{name} is positional-only, so it cannot be passed by keyword"
        if name.startswith("*"):
            return f"*{signature.var_positional} collects an argument, so those before it cannot be passed by keyword"
        if _would_be_mangled(name):
            return f"{name} is a private name, so it cannot be passed by keyword in a class"
        if keyword.iskeyword(name):
            return f"{name} is a keyword of Python, so it cannot be passed by keyword"
    return None


# ---- the new text ------------------------------------------------------------------------------------------


def _count(text: str, start: int, end: int, character: str) -> int:
    return sum(
        text[position] == character
        for position in significant_characters(text, start, end)
    )


def _end_with_parentheses_opened_in(
    text: str, gap_start: int, node_start: int, node_end: int
) -> int:
    return end_with_closing_parentheses(
        text, node_end, _count(text, gap_start, node_start, "(")
    )


def _reordered_arguments(plan: _CallPlan) -> ReorderedList:
    file, call = plan.file, plan.call
    text = file.text
    opening = next(
        position
        for position in significant_characters(
            text, file.end_offset(call.func), file.end_offset(call)
        )
        if text[position] == "("
    )
    items = []
    position = opening + 1
    for index, argument in enumerate(call.args):
        prefix = f"{plan.names[index]}=" if index in plan.names else ""
        start, end = file.start_offset(argument), file.end_offset(argument)
        if (
            start == opening
        ):  # `f(x for x in y)`, whose parentheses are those of the call
            items.append(ListItem(start + 1, end - 1, prefix, bool(prefix)))
            break
        openings = [
            parenthesis
            for parenthesis in significant_characters(text, position, start)
            if text[parenthesis] == "("
        ]
        needs_parentheses = isinstance(argument, newer_syntax.NamedExpr)
        items.append(
            ListItem(
                min([*openings, start]),
                end_with_closing_parentheses(text, end, len(openings)),
                prefix,
                bool(prefix) and needs_parentheses and not openings,
            )
        )
        position = items[-1].end
    end_of_list = file.end_offset(call) - 1
    if call.keywords:
        end_of_list = file.start_offset(call.keywords[0])
    return ReorderedList(file, opening + 1, end_of_list, items, plan.new_order)


def _reordered_parameters(function: _Function, new: _Signature) -> ReorderedList:
    file = function.file
    text = file.text
    items = []
    names = []
    for parameter, default in _parameters_with_defaults(function.node.args):
        start = end = file.start_offset(parameter)
        end = file.end_offset(parameter)
        if parameter.annotation is not None:
            name_end = start + len(_name_at(text, start))
            end = _end_with_parentheses_opened_in(
                text,
                name_end,
                file.start_offset(parameter.annotation),
                file.end_offset(parameter.annotation),
            )
        if default is not None:
            end = _end_with_parentheses_opened_in(
                text, end, file.start_offset(default), file.end_offset(default)
            )
        items.append(ListItem(start, end))
        names.append(parameter.arg)
    opening = text.rindex("(", 0, items[0].start)
    closing = next(
        position
        for position in significant_characters(text, items[-1].end, len(text))
        if text[position] == ")"
    )
    return ReorderedList(
        file, opening + 1, closing, items, [names.index(name) for name in new.names]
    )


def _name_at(text: str, start: int) -> str:
    match = re.match(r"\w+", text[start:])
    assert match is not None
    return match.group()


# ---- the argument check ------------------------------------------------------------------------------------


class _ArgumentCheck:
    """Compares each edited module with the old one after exactly the intended change, and binds every call again.

    When two parameters could take the same values, a call that was missed or rewritten wrongly still runs, so nothing
    else would show it.
    """

    def __init__(
        self,
        workspace: Workspace,
        new_workspace: Workspace,
        function: _Function,
        old: _Signature,
        new: _Signature,
        plans: list[_CallPlan],
    ) -> None:
        self.workspace = workspace
        self.new_workspace = new_workspace
        self.function = function
        self.old = old
        self.new = new
        self.plans = plans
        self.copies: dict[int, ast.AST] = {}
        """The node of the expected tree for each old node, by id."""
        self.new_nodes: dict[int, ast.AST] = {}
        """The node of the new tree for each old node, by id."""

    def run(self) -> None:
        self._compare_trees()
        self._compare_bound_arguments()

    @staticmethod
    def _failed(message: str) -> RefusalError:
        return RefusalError(RefusalCodes.INTERNAL_VERIFICATION_FAILED, message)

    def _compare_trees(self) -> None:
        expected = {}
        files = [self.function.file, *(plan.file for plan in self.plans)]
        for path, file in {file.path: file for file in files}.items():
            expected[path] = copy.deepcopy(file.tree)
            for old_node, copied in zip_strict(
                list(ast.walk(file.tree)), list(ast.walk(expected[path]))
            ):
                self.copies[id(old_node)] = copied
        self._reorder_copied_parameters()
        for plan in self.plans:
            self._rewrite_copied_call(plan)
        new_nodes_of_copies = {}
        for path, tree in expected.items():
            new_tree = self.new_workspace.file(path).tree
            if syntax_trees.dump(tree) != syntax_trees.dump(new_tree):
                raise self._failed(
                    f"{path} changed in a way other than reordering the parameters and the arguments."
                )
            for copied, new_node in zip_strict(
                list(ast.walk(tree)), list(ast.walk(new_tree))
            ):
                new_nodes_of_copies[id(copied)] = new_node
        self.new_nodes = {
            old_id: new_nodes_of_copies[id(copied)]
            for old_id, copied in self.copies.items()
            if id(copied) in new_nodes_of_copies
        }

    def _reorder_copied_parameters(self) -> None:
        arguments = self.copies[id(self.function.node)].args
        defaults = {
            parameter.arg: default
            for parameter, default in _parameters_with_defaults(arguments)
        }
        for parameters, names in (
            (arguments.posonlyargs, self.new.positional_only),
            (arguments.args, self.new.positional_or_keyword),
            (arguments.kwonlyargs, self.new.keyword_only),
        ):
            parameters.sort(key=lambda parameter: names.index(parameter.arg))
        arguments.defaults = [
            defaults[name] for name in self.new.positional if defaults[name] is not None
        ]
        arguments.kw_defaults = [defaults[name] for name in self.new.keyword_only]

    def _rewrite_copied_call(self, plan: _CallPlan) -> None:
        call = self.copies[id(plan.call)]
        arguments = [call.args[index] for index in plan.new_order]
        first_named = min(plan.names, default=len(arguments))
        call.args = arguments[:first_named]
        call.keywords = [
            *(
                ast.keyword(plan.names[index], arguments[index])
                for index in range(first_named, len(arguments))
            ),
            *call.keywords,
        ]

    def _compare_bound_arguments(self) -> None:
        context = AnalyzedWorkspace(
            self.new_workspace, analyze_workspace(self.new_workspace)
        )
        new_function = self.new_nodes[id(self.function.node)]
        assert isinstance(new_function, (ast.FunctionDef, ast.AsyncFunctionDef))
        signature = _Signature.of(new_function.args)
        if signature != self.new:
            raise self._failed("The parameters are not in the new order.")
        calls = _all_calls_of_function_if_known(context, new_function)
        if isinstance(calls, _WhyCallsAreNotTraced):
            raise self._failed(
                f"The calls cannot be found after the change, because {calls.description}."
            )
        planned = {id(self.new_nodes[id(plan.call)]) for plan in self.plans}
        if planned != {id(call) for _, call in calls}:
            raise self._failed("The change adds or removes a call of the function.")
        for plan in self.plans:
            before, _ = _bound_arguments(plan.call, self.old)
            after, _ = _bound_arguments(self.new_nodes[id(plan.call)], signature)
            if before is None or after is None:
                raise self._failed("A call does not match the parameters.")
            if {name: id(self.new_nodes[id(value)]) for name, value in before} != {
                name: id(value) for name, value in after
            }:
                raise self._failed("An argument would reach another parameter.")


def _add_command_line_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        f"--{PARAMETERS_OPTION}",
        nargs="+",
        required=True,
        metavar="NAME",
        help="all the parameters, in the new order",
    )
    command.add_argument(
        "--allow-evaluation-order-changes",
        action="store_true",
        help="reorder arguments whose order may matter, where they cannot be passed by keyword; this can change behavior",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="reorder-parameters",
    help="change the order of a function's parameters and update every call",
    location_kind=AtCursor(),
    request_class=ReorderParametersRequest,
    run=reorder_parameters,
    request_from_options=lambda location, options: ReorderParametersRequest(
        location.file,
        location.start,
        parameters_in_new_order_from(options),
        true_or_false_option(options, ALLOW_EVALUATION_ORDER_CHANGES_OPTION),
        location.selection_pattern,
    ),
    add_command_line_options=_add_command_line_options,
    request_from_command_line=lambda location, arguments: ReorderParametersRequest(
        location.file,
        location.start,
        tuple(arguments.parameters),
        arguments.allow_evaluation_order_changes,
        location.selection_pattern,
    ),
)
