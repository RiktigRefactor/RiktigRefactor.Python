"""Extract Variable: assigns a selected expression to a new local just before its statement, and uses the local instead.

See docs/extract-variable.md. The expression's evaluation moves to the new statement, ahead of everything its own
statement evaluates before it, so the tool refuses unless that cannot be observed.
"""

import ast
import keyword
import unicodedata
from dataclasses import dataclass

from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.local_variables import DYNAMIC_ACCESS_POSSIBLE
from riktigrefactor.protocol import ExtractVariableRequest, RefusalCodes, RefusalError, Result, Success, returning_refusals
from riktigrefactor.rename_codes import RenameRefusalCodes
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Scope,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    analyze_workspace,
)
from riktigrefactor.source_statements import is_fully_parenthesized, newline_of, parent_map
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace
from riktigrefactor.refactoring_descriptor import OverRange, RefactoringDescriptor, required_name


class ExtractVariableCodes:
    """The refusal codes of Extract Variable (see refusal-codes.md)."""

    INVALID_IDENTIFIER = RenameRefusalCodes.INVALID_IDENTIFIER
    NAME_ALREADY_USED = "name-already-used"
    STATEMENT_NOT_SUPPORTED = "statement-not-supported"
    EXPRESSION_NOT_EXTRACTABLE = "expression-not-extractable"
    EVALUATED_CONDITIONALLY = "evaluated-conditionally"
    EVALUATION_ORDER_CHANGES = "evaluation-order-changes"


_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_NESTED_SCOPE_NODES = (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_SOURCE_TEXT_STRING_NODES = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr", "FormattedValue", "Interpolation") if hasattr(ast, name)
)
_GLOBAL_BINDING_ROLES_THAT_RUN_ONCE = frozenset(
    {OccurrenceRole.WRITE, OccurrenceRole.DEFINITION, OccurrenceRole.IMPORT_BINDING}
)


def _refuse(code: str, message: str, file: SourceFile | None = None, node: ast.AST | None = None) -> RefusalError:
    location = file.location_of_node(node) if file is not None and node is not None else None
    return RefusalError(code, message, location)


@dataclass
class _Selection:
    file: SourceFile
    parents: dict[int, ast.AST]
    start: int
    """Start offset of the expression; parentheses that the selection includes around it are not part of it."""
    end: int
    expression: ast.expr


@returning_refusals
def extract_variable(request: ExtractVariableRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    _check_new_name(request.new_name)
    selection = _locate_expression(request, workspace)
    file, parents, expression = selection.file, selection.parents, selection.expression
    _check_expression_can_stand_alone(file, expression)
    evaluated_before, statement = _evaluated_before_in_statement(file, parents, expression)
    function = _function_of_statement(file, parents, statement)
    _check_statement_starts_its_line(file, statement)

    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    bindings = context.bindings
    function_scope = bindings.module_of_file(file.path).scope_of(function)
    if function_scope is None:
        raise RefusalError(RefusalCodes.UNSUPPORTED_SCOPING, "The function's scope is not in the binding model.")
    new_symbol = Symbol(SymbolKind.BINDING, file.module_key, function_scope.path, request.new_name)
    _check_name_is_unused(file, function, request.new_name)
    for _, description, location in find_dynamic_access(context, [new_symbol]):
        raise RefusalError(DYNAMIC_ACCESS_POSSIBLE, f"{description} may see the new variable by its spelling.", location)

    stability = _Stability(context, file, parents, function_scope, statement)
    for earlier in evaluated_before:
        for node in ast.walk(earlier):
            if isinstance(node, ast.NamedExpr):
                raise _refuse(
                    ExtractVariableCodes.EVALUATION_ORDER_CHANGES,
                    "This assignment with := is evaluated before the selection in its statement, and the selection "
                    "could read what it assigns.",
                    file,
                    node,
                )
    if evaluated_before and not stability.is_stable(expression):
        for earlier in evaluated_before:
            if not stability.is_stable(earlier):
                raise _refuse(
                    ExtractVariableCodes.EVALUATION_ORDER_CHANGES,
                    "This is evaluated before the selection in its statement, and the order might be observed: "
                    "it or the selection may run code, raise, or read something the other could change. "
                    "Select a larger expression that includes it, or one that is evaluated first.",
                    file,
                    earlier,
                )

    edits, layout = _edits(workspace, selection, statement, request.new_name)
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _check_new_bindings(bindings, analyze_workspace(new_workspace), selection, layout, new_symbol)
    return Success(workspace.root_text, tuple(edits))


def _check_new_name(new_name: str) -> None:
    if not new_name.isidentifier() or keyword.iskeyword(new_name):
        raise _refuse(ExtractVariableCodes.INVALID_IDENTIFIER, f"{new_name!r} is not a valid identifier.")
    if unicodedata.normalize("NFKC", new_name) != new_name:
        raise _refuse(
            ExtractVariableCodes.INVALID_IDENTIFIER,
            f"{new_name!r} is not NFKC-normalized, so Python would spell it differently.",
        )
    if new_name.startswith("__"):
        raise _refuse(
            ExtractVariableCodes.INVALID_IDENTIFIER,
            f"{new_name!r} starts with two underscores, which Python mangles in classes or looks up by spelling.",
        )


# --------------------------------------------------------------------------------------------------------------------
# The selected expression
# --------------------------------------------------------------------------------------------------------------------


def _locate_expression(request: ExtractVariableRequest, workspace: Workspace) -> _Selection:
    file = workspace.file(request.file)
    text = file.text
    start = file.offset_of_position(request.start)
    end = file.offset_of_position(request.end)
    if start > end:
        raise RefusalError(RefusalCodes.INVALID_SELECTION, "The selection ends before it starts.")
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        raise RefusalError(RefusalCodes.INVALID_SELECTION, "The selection is empty.")
    expression_by_span: dict[tuple[int, int], ast.expr] = {}
    for node in ast.walk(file.tree):
        if isinstance(node, ast.expr):
            expression_by_span.setdefault((file.start_offset(node), file.end_offset(node)), node)
    inner_start, inner_end = start, end
    while inner_start < inner_end:
        expression = expression_by_span.get((inner_start, inner_end))
        if expression is not None:
            if not (inner_start == start or is_fully_parenthesized(text[start:end])):
                break
            return _Selection(file, parent_map(file.tree), inner_start, inner_end, expression)
        if not (text[inner_start] == "(" and text[inner_end - 1] == ")"):
            break
        inner_start += 1
        inner_end -= 1
        while inner_start < inner_end and text[inner_start].isspace():
            inner_start += 1
        while inner_end > inner_start and text[inner_end - 1].isspace():
            inner_end -= 1
    raise RefusalError(
        RefusalCodes.INVALID_SELECTION,
        "The selection must be exactly one expression.",
        file.location_of_offsets(start, end),
    )


def _check_expression_can_stand_alone(file: SourceFile, expression: ast.expr) -> None:
    """The expression must be a value that can be the right side of an assignment, with no scope or binding of its own."""
    if isinstance(expression, (ast.Starred, ast.Slice)):
        raise _refuse(
            ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE, "A starred item or a slice is not a value.", file, expression
        )
    if not isinstance(getattr(expression, "ctx", ast.Load()), ast.Load):
        raise _refuse(
            ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
            "The selection is assigned to or deleted, so it is not a value.",
            file,
            expression,
        )
    for node in ast.walk(expression):
        if isinstance(node, ast.NamedExpr):
            raise _refuse(
                ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
                "The selection assigns a variable with :=, which could change what is evaluated before it.",
                file,
                node,
            )
        if isinstance(node, _NESTED_SCOPE_NODES):
            raise _refuse(
                ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
                "The selection contains a lambda or a comprehension, which is not supported.",
                file,
                node,
            )


def _evaluated_before_in_statement(
    file: SourceFile, parents: dict[int, ast.AST], expression: ast.expr
) -> tuple[list[ast.AST], ast.stmt]:
    """What the statement evaluates before the expression, and the statement; refuses if it is not evaluated exactly once.

    Follows the Language Reference's evaluation order (left to right, the value of an assignment before its targets)
    from the expression up to its statement, and refuses every construct it does not model.
    """
    evaluated_before: list[ast.AST] = []
    child: ast.AST = expression
    while True:
        parent = parents.get(id(child))
        if parent is None:
            raise _refuse(ExtractVariableCodes.STATEMENT_NOT_SUPPORTED, "The selection is not in a statement.")
        if isinstance(parent, ast.stmt):
            evaluated_before[:0] = _evaluated_before_in_statement_itself(file, parent, child)
            return evaluated_before, parent
        evaluated_before[:0] = _evaluated_before_in_expression(file, parent, child)
        child = parent


def _evaluated_before_in_expression(file: SourceFile, parent: ast.AST, child: ast.AST) -> list[ast.AST]:
    def conditional(why: str) -> RefusalError:
        return _refuse(
            ExtractVariableCodes.EVALUATED_CONDITIONALLY,
            f"The selection {why}, so it is not always evaluated exactly once; a variable assigned before the "
            "statement would evaluate it every time.",
            file,
            parent,
        )

    if isinstance(parent, ast.BoolOp):
        if child is not parent.values[0]:
            raise conditional("is an operand of `and` or `or` after the first")
        return []
    if isinstance(parent, ast.IfExp):
        if child is not parent.test:
            raise conditional("is a branch of a conditional expression")
        return []
    if isinstance(parent, ast.Compare):
        if child is parent.left:
            return []
        if child is parent.comparators[0]:
            return [parent.left]
        raise conditional("is a later operand of a chained comparison")
    if isinstance(parent, ast.BinOp):
        return _before(child, [parent.left, parent.right])
    if isinstance(parent, (ast.UnaryOp, ast.Await, ast.Yield, ast.YieldFrom, ast.Starred, ast.keyword)):
        return []
    if isinstance(parent, ast.Attribute):
        return []
    if isinstance(parent, ast.Subscript):
        return _before(child, [parent.value, parent.slice])
    if isinstance(parent, ast.Slice):
        return _before(child, [parent.lower, parent.upper, parent.step])
    if isinstance(parent, (ast.Tuple, ast.List, ast.Set)):
        return _before(child, parent.elts)
    if isinstance(parent, ast.Dict):
        in_order: list[ast.AST | None] = []
        for key, value in zip(parent.keys, parent.values):
            in_order.extend((key, value))
        return _before(child, in_order)
    if isinstance(parent, ast.Call):
        last_positional = max((file.start_offset(argument) for argument in parent.args), default=-1)
        if any(file.start_offset(keyword_argument) < last_positional for keyword_argument in parent.keywords):
            raise _refuse(
                ExtractVariableCodes.EVALUATION_ORDER_CHANGES,
                "A keyword argument comes before a positional argument in this call, and Python evaluates them in a "
                "different order than they are written; this is not supported.",
                file,
                parent,
            )
        return _before(child, [parent.func, *parent.args, *parent.keywords])
    if isinstance(parent, _SOURCE_TEXT_STRING_NODES):
        raise _refuse(
            ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
            "The selection is inside an f-string or template string, which can show its source text.",
            file,
            parent,
        )
    if isinstance(parent, (ast.comprehension, ast.arguments, *_NESTED_SCOPE_NODES)):
        raise conditional("is inside a lambda or a comprehension")
    raise _refuse(
        ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
        f"The selection is inside {type(parent).__name__}, where the tool does not model when it is evaluated.",
        file,
        parent,
    )


def _before(child: ast.AST, in_order: list) -> list[ast.AST]:
    position = next(index for index, node in enumerate(in_order) if node is child)
    return [node for node in in_order[:position] if node is not None]


def _evaluated_before_in_statement_itself(file: SourceFile, statement: ast.stmt, child: ast.AST) -> list[ast.AST]:
    def not_supported(why: str) -> RefusalError:
        return _refuse(
            ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
            f"The selection {why}. Supported: the value of an expression statement, an assignment, an augmented "
            "assignment, `return`, or `raise`, the condition of an `if` (not `elif`), and the iterable of a `for`.",
            file,
            statement,
        )

    if isinstance(statement, (ast.Expr, ast.Return, ast.Assign)) and child is statement.value:
        if isinstance(statement, ast.Expr) and isinstance(child, ast.Constant) and isinstance(child.value, str):
            raise not_supported("is a string statement, which may be a docstring")
        return []
    if isinstance(statement, ast.AugAssign) and child is statement.value:
        return [statement.target]
    if isinstance(statement, ast.If) and child is statement.test:
        if file.text.startswith("elif", file.start_offset(statement)):
            raise not_supported("is the condition of an `elif`, before which no statement can go")
        return []
    if isinstance(statement, (ast.For, ast.AsyncFor)) and child is statement.iter:
        return []
    if isinstance(statement, ast.Raise):
        return _before(child, [statement.exc, statement.cause])
    if isinstance(statement, (ast.Assign, ast.AugAssign)):
        raise not_supported("is in an assignment target, which is evaluated after the value")
    if isinstance(statement, (ast.While, ast.Assert)):
        raise not_supported("is in a `while` or `assert` condition, which is not evaluated exactly once")
    raise not_supported(f"is in a {type(statement).__name__} statement in a position that is not supported")


def _function_of_statement(file: SourceFile, parents: dict[int, ast.AST], statement: ast.stmt) -> ast.AST:
    node: ast.AST = statement
    while True:
        node = parents[id(node)]
        if isinstance(node, _FUNCTION_NODES):
            return node
        if isinstance(node, (ast.ClassDef, ast.Module)):
            raise _refuse(
                ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
                "The statement is directly in a class body or at module level, where a new variable is visible as an "
                "attribute; only statements of functions are supported.",
                file,
                statement,
            )


def _check_statement_starts_its_line(file: SourceFile, statement: ast.stmt) -> None:
    start = file.start_offset(statement)
    line_start = file.line_start_offset(file.position_of_offset(start).line)
    if file.text[line_start:start].strip(" \t\f") != "":
        raise _refuse(
            ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
            "The statement does not start its line (it follows `;` or a colon), so the new assignment has no place.",
            file,
            statement,
        )


# --------------------------------------------------------------------------------------------------------------------
# The new name
# --------------------------------------------------------------------------------------------------------------------


def _names_bound_or_used_in(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for inner in ast.walk(node):
        if isinstance(inner, ast.Name):
            names.add(inner.id)
        elif isinstance(inner, ast.arg):
            names.add(inner.arg)
        elif isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(inner.name)
        elif isinstance(inner, ast.alias):
            names.add(inner.asname or inner.name.split(".")[0])
        elif isinstance(inner, (ast.Global, ast.Nonlocal)):
            names.update(inner.names)
        elif isinstance(inner, ast.ExceptHandler) and inner.name:
            names.add(inner.name)
        elif isinstance(inner, (ast.MatchAs, ast.MatchStar)) and inner.name:
            names.add(inner.name)
        elif isinstance(inner, ast.MatchMapping) and inner.rest:
            names.add(inner.rest)
        elif hasattr(ast, "TypeVar") and isinstance(inner, (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)):
            names.add(inner.name)
    return names


def _check_name_is_unused(file: SourceFile, function: ast.AST, new_name: str) -> None:
    """A new local must not capture, shadow, or merge with any name that the function or code nested in it uses."""
    names = _names_bound_or_used_in(function)
    private_names = [name for name in names if name.startswith("__") and not name.endswith("__")]
    mangled_form_of_a_private_name = new_name.startswith("_") and any(new_name.endswith(name) for name in private_names)
    if new_name in names or mangled_form_of_a_private_name:
        raise _refuse(
            ExtractVariableCodes.NAME_ALREADY_USED,
            f"The function already uses the name {new_name}, or a function or class inside it does; a new local "
            "with that name could change what it refers to. Choose another name.",
            file,
            function,
        )


# --------------------------------------------------------------------------------------------------------------------
# Evaluation order
# --------------------------------------------------------------------------------------------------------------------


class _Stability:
    """Decides whether an expression is stable: evaluating it has no effect, cannot raise, and gives the same value
    before or after any other code of the statement runs.

    Stable are literals, tuples and lists of stable items, and names that are bound and that nothing in between can
    rebind: a local of the function that is assigned before the statement and is never deleted or assigned
    elsewhere, a module global that is bound once before the function's definition, or a builtin that the program
    does not replace.
    """

    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        parents: dict[int, ast.AST],
        function_scope: Scope,
        statement: ast.stmt,
    ) -> None:
        self.context = context
        self.bindings: WorkspaceBindings = context.bindings
        self.file = file
        self.parents = parents
        self.function_scope = function_scope
        self.statement = statement

    def is_stable(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Constant):
            return True
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return isinstance(node.operand, ast.Constant) and type(node.operand.value) in (int, float, complex)
        if isinstance(node, (ast.Tuple, ast.List)):
            return all(not isinstance(item, ast.Starred) and self.is_stable(item) for item in node.elts)
        if isinstance(node, ast.Name):
            occurrences = self.bindings.module_of_file(self.file.path).occurrences_of_node(node)
            if len(occurrences) != 1 or occurrences[0].alternatives:
                return False
            return self._is_stable_name(occurrences[0])
        return False

    def _is_stable_name(self, occurrence: Occurrence) -> bool:
        symbol = occurrence.symbol
        if symbol.kind is SymbolKind.BINDING and symbol.scope == self.function_scope.path:
            return self._is_local_assigned_before_statement(symbol)
        if symbol.is_module_global and symbol.module == self.file.module_key:
            return self._is_global_bound_once_before_function(symbol)
        if symbol.kind is SymbolKind.BUILTIN:
            return self._is_builtin_never_replaced(symbol)
        return False

    def _is_local_assigned_before_statement(self, symbol: Symbol) -> bool:
        occurrences = self.bindings.occurrences_of(symbol)
        for occurrence in occurrences:
            if occurrence.role in (OccurrenceRole.DELETE, OccurrenceRole.EXCEPT_NAME):
                return False
            if occurrence.role in (OccurrenceRole.NONLOCAL_DECLARATION, OccurrenceRole.GLOBAL_DECLARATION):
                return False
            if occurrence.role is not OccurrenceRole.READ and occurrence.scope is not self.function_scope:
                return False
        if any(occurrence.role is OccurrenceRole.PARAMETER for occurrence in occurrences):
            return True
        targets = {id(o.node) for o in occurrences if o.role is OccurrenceRole.WRITE}
        return any(
            isinstance(earlier, ast.Assign) and _assigns_one_of(earlier.targets, targets)
            for earlier in self._statements_that_run_before_the_statement()
        )

    def _statements_that_run_before_the_statement(self) -> list[ast.stmt]:
        """Earlier statements of each block that contains the statement, up to the function's body."""
        earlier: list[ast.stmt] = []
        node: ast.AST = self.statement
        while node is not self.function_scope.node:
            parent = self.parents[id(node)]
            for _, value in ast.iter_fields(parent):
                if isinstance(value, list) and any(item is node for item in value):
                    earlier.extend(value[: next(i for i, item in enumerate(value) if item is node)])
            node = parent
        return earlier

    def _is_global_bound_once_before_function(self, symbol: Symbol) -> bool:
        if self.bindings.global_may_be_rebound_elsewhere(symbol):
            return False
        occurrences = self.bindings.occurrences_of(symbol)
        if any(o.role in (OccurrenceRole.DELETE, OccurrenceRole.GLOBAL_DECLARATION) for o in occurrences):
            return False
        binding_occurrences = self.bindings.binding_occurrences_of(symbol)
        if len(binding_occurrences) != 1 or binding_occurrences[0].role not in _GLOBAL_BINDING_ROLES_THAT_RUN_ONCE:
            return False
        binding = binding_occurrences[0]
        if binding.file != self.file.path or binding.scope.parent is not None:
            return False
        module_body = self.file.tree.body
        binding_statement = _top_level_statement_of(self.parents, binding.node)
        function_statement = _top_level_statement_of(self.parents, self.function_scope.node)
        if binding_statement is None or function_statement is None:
            return False
        if binding.role is OccurrenceRole.WRITE and not (
            isinstance(binding_statement, ast.Assign) and _assigns_one_of(binding_statement.targets, {id(binding.node)})
        ):
            return False
        if binding.role is OccurrenceRole.DEFINITION and binding.node is not binding_statement:
            return False
        binding_index = next(i for i, s in enumerate(module_body) if s is binding_statement)
        function_index = next(i for i, s in enumerate(module_body) if s is function_statement)
        return binding_index < function_index

    def _is_builtin_never_replaced(self, symbol: Symbol) -> bool:
        module_global = Symbol(SymbolKind.BINDING, self.file.module_key, (), symbol.name)
        if self.bindings.occurrences_of(module_global) or self.bindings.global_may_be_rebound_elsewhere(module_global):
            return False
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.Attribute) and node.attr == symbol.name and not isinstance(node.ctx, ast.Load):
                    return False
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("setattr", "delattr"):
                    return False
        return True


def _assigns_one_of(targets: list[ast.expr], target_node_ids: set[int]) -> bool:
    """Whether a name among the targets (also inside tuples, lists, and starred targets) is one of the nodes."""
    for target in targets:
        if isinstance(target, ast.Name) and id(target) in target_node_ids:
            return True
        if isinstance(target, (ast.Tuple, ast.List)) and _assigns_one_of(target.elts, target_node_ids):
            return True
        if isinstance(target, ast.Starred) and _assigns_one_of([target.value], target_node_ids):
            return True
    return False


def _top_level_statement_of(parents: dict[int, ast.AST], node: ast.AST) -> ast.stmt | None:
    while True:
        parent = parents.get(id(node))
        if parent is None:
            return None
        if isinstance(parent, ast.Module):
            return node if isinstance(node, ast.stmt) else None
        node = parent


# --------------------------------------------------------------------------------------------------------------------
# Edits and their check
# --------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Layout:
    insertion_offset: int
    """Where the new statement is inserted: the start of the statement's line, in the text before the edits."""
    target_offset: int
    """Where the new name is written in the new statement, in the text after the edits."""
    value_offset: int
    """Where the copied selection starts in the new statement, in the text after the edits."""
    inserted_length: int


def _edits(workspace: Workspace, selection: _Selection, statement: ast.stmt, new_name: str):
    file = selection.file
    text = file.text
    statement_offset = file.start_offset(statement)
    line_start = file.line_start_offset(file.position_of_offset(statement_offset).line)
    indentation = text[line_start:statement_offset]
    value = text[selection.start : selection.end]
    spans_lines = "\n" in value or "\r" in value
    opening = ""
    if spans_lines and not is_fully_parenthesized(value):
        opening = "("
        value = f"({value})"
    inserted = f"{indentation}{new_name} = {value}{newline_of(text)}"
    layout = _Layout(
        insertion_offset=line_start,
        target_offset=line_start + len(indentation),
        value_offset=line_start + len(indentation) + len(new_name) + len(" = ") + len(opening),
        inserted_length=len(inserted),
    )
    edits = [
        workspace.edit(file.path, line_start, line_start, inserted),
        workspace.edit(file.path, selection.start, selection.end, new_name),
    ]
    return edits, layout


def _check_new_bindings(
    before: WorkspaceBindings, after: WorkspaceBindings, selection: _Selection, layout: _Layout, new_symbol: Symbol
) -> None:
    """The copied names bind as they did, and the new name is one new local, written once and read once."""
    path = selection.file.path

    def failed(message: str) -> RefusalError:
        return RefusalError(RefusalCodes.INTERNAL_VERIFICATION_FAILED, message)

    after_by_start: dict[tuple[int, OccurrenceRole], list[Occurrence]] = {}
    for occurrence in after.occurrences_in_file(path):
        after_by_start.setdefault((occurrence.start_offset, occurrence.role), []).append(occurrence)
    copied = [
        o for o in before.occurrences_in_file(path) if selection.start <= o.start_offset and o.end_offset <= selection.end
    ]
    for old in copied:
        new_start = layout.value_offset + (old.start_offset - selection.start)
        candidates = after_by_start.get((new_start, old.role), [])
        if len(candidates) != 1:
            raise failed(f"{old.source_name} in the new assignment has no counterpart.")
        new = candidates[0]
        if (new.symbol, new.alternatives, after.origin_of(new.symbol)) != (
            old.symbol,
            old.alternatives,
            before.origin_of(old.symbol),
        ):
            raise failed(f"{old.source_name} binds to something else in the new assignment.")
    inserted_end = layout.insertion_offset + layout.inserted_length
    inserted_occurrences = [
        o for o in after.occurrences_in_file(path) if layout.insertion_offset <= o.start_offset < inserted_end
    ]
    if len(inserted_occurrences) != len(copied) + 1:
        raise failed("The new assignment has names that the selection did not have.")
    write = after_by_start.get((layout.target_offset, OccurrenceRole.WRITE), [])
    read = after_by_start.get((selection.start + layout.inserted_length, OccurrenceRole.READ), [])
    if len(write) != 1 or len(read) != 1 or write[0].symbol != new_symbol or read[0].symbol != new_symbol:
        raise failed("The new variable is not one local of the function, written and then read.")
    if len(after.occurrences_of(new_symbol)) != 2 or read[0].alternatives:
        raise failed("The new variable is used somewhere else too.")


DESCRIPTOR = RefactoringDescriptor(
    name="extract-variable",
    help="assign an expression to a new variable just before its statement",
    location_kind=OverRange("the expression"),
    request_class=ExtractVariableRequest,
    run=extract_variable,
    request_from_options=lambda location, options: ExtractVariableRequest(
        location.file, location.start, location.end, required_name(options, "newName"), location.selection_pattern
    ),
    add_command_line_options=lambda command: command.add_argument("--new-name", required=True),
    request_from_command_line=lambda location, arguments: ExtractVariableRequest(
        location.file, location.start, location.end, arguments.new_name, location.selection_pattern
    ),
)
