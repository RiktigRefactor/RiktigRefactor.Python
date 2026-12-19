"""Extract Variable: assigns a selected expression to a new local just before its statement, and uses the local instead.

See docs/extract-variable.md. The expression's evaluation moves to the new statement, ahead of everything its own
statement evaluates before it, so the tool refuses unless that cannot be observed.
"""

import argparse
import ast
import io
import keyword
import tokenize
import unicodedata
from dataclasses import dataclass, replace

from riktigrefactor.constant_folding import is_inside_an_expression_python_folds
from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.local_variables import DYNAMIC_ACCESS_POSSIBLE
from riktigrefactor.protocol import (
    ExtractVariableRequest,
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    allow_fewer_evaluations_from_options,
    locations_from_json,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    parse_range,
    required_name,
)
from riktigrefactor.rename_codes import RenameRefusalCodes
from riktigrefactor.selection_pattern import (
    check_location_pattern,
    check_selection_pattern,
)
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Scope,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    is_fully_parenthesized,
    newline_of,
    parent_map,
)
from riktigrefactor.truth_tests import truth_tests_would_change
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class ExtractVariableCodes:
    """The refusal codes of Extract Variable (see refusal-codes.md)."""

    INVALID_IDENTIFIER = RenameRefusalCodes.INVALID_IDENTIFIER
    NAME_ALREADY_USED = "name-already-used"
    STATEMENT_NOT_SUPPORTED = "statement-not-supported"
    EXPRESSION_NOT_EXTRACTABLE = "expression-not-extractable"
    EVALUATED_CONDITIONALLY = "evaluated-conditionally"
    EVALUATION_ORDER_CHANGES = "evaluation-order-changes"
    OCCURRENCE_NOT_EQUAL = "occurrence-not-equal"
    OCCURRENCE_NOT_SUPPORTED = "occurrence-not-supported"
    EXPRESSION_NOT_STABLE = "expression-not-stable"
    COMMENT_WOULD_BE_LOST = "comment-would-be-lost"
    TRUTH_TEST_COUNT_CHANGES = "truth-test-count-changes"


FEWER_EVALUATIONS_WARNING = "fewer-evaluations"

_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_NESTED_SCOPE_NODES = (
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)
_SOURCE_TEXT_STRING_NODES = tuple(
    getattr(ast, name)
    for name in ("JoinedStr", "TemplateStr", "FormattedValue", "Interpolation")
    if hasattr(ast, name)
)
_GLOBAL_BINDING_ROLES_THAT_RUN_ONCE = frozenset(
    {OccurrenceRole.WRITE, OccurrenceRole.DEFINITION, OccurrenceRole.IMPORT_BINDING}
)


def _refuse(
    code: str, message: str, file: SourceFile | None = None, node: ast.AST | None = None
) -> RefusalError:
    location = (
        file.location_of_node(node) if file is not None and node is not None else None
    )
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
    for location in request.additional_occurrences:
        check_location_pattern(location, workspace)
    _check_new_name(request.new_name)
    selection = _locate_expression(request, workspace)
    file, parents, expression = selection.file, selection.parents, selection.expression
    _check_expression_can_stand_alone(file, expression)
    _check_not_inside_an_expression_python_folds(file, parents, expression)
    _check_truth_is_tested_as_often(file, parents, expression, expression)
    evaluated_before, statement = _evaluated_before_in_statement(
        file, parents, expression
    )
    function = _function_of_statement(file, parents, statement)
    _check_statement_starts_its_line(file, statement)

    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    bindings = context.bindings
    function_scope = bindings.module_of_file(file.path).scope_of(function)
    if function_scope is None:
        raise RefusalError(
            RefusalCodes.UNSUPPORTED_SCOPING,
            "The function's scope is not in the binding model.",
        )
    new_symbol = Symbol(
        SymbolKind.BINDING, file.module_key, function_scope.path, request.new_name
    )
    _check_name_is_unused(file, function, request.new_name)
    for _, description, location in find_dynamic_access(context, [new_symbol]):
        raise RefusalError(
            DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may see the new variable by its spelling.",
            location,
        )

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

    additional = _additional_occurrences(
        workspace, selection, statement, request.additional_occurrences
    )
    warnings: tuple[RefactoringWarning, ...] = ()
    if additional and not _one_value_can_serve_every_occurrence(
        stability, selection.expression
    ):
        _check_fewer_evaluations_are_allowed(
            stability, selection, request.allow_fewer_evaluations
        )
        warnings = (
            RefactoringWarning(
                FEWER_EVALUATIONS_WARNING,
                "The expression is now evaluated once where it was evaluated at each occurrence, so the program "
                "can behave differently.",
                file.location_of_node(expression),
            ),
        )

    edits, layout = _edits(
        workspace, selection, statement, additional, request.new_name
    )
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _check_new_bindings(
        bindings,
        analyze_workspace(new_workspace),
        selection,
        additional,
        layout,
        new_symbol,
    )
    return Success(workspace.root_text, tuple(edits), warnings)


def _check_new_name(new_name: str) -> None:
    if not new_name.isidentifier() or keyword.iskeyword(new_name):
        raise _refuse(
            ExtractVariableCodes.INVALID_IDENTIFIER,
            f"{new_name!r} is not a valid identifier.",
        )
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


def _locate_expression(
    request: ExtractVariableRequest, workspace: Workspace
) -> _Selection:
    file = workspace.file(request.file)
    text = file.text
    start = file.offset_of_position(request.start)
    end = file.offset_of_position(request.end)
    if start > end:
        raise RefusalError(
            RefusalCodes.INVALID_SELECTION, "The selection ends before it starts."
        )
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        raise RefusalError(RefusalCodes.INVALID_SELECTION, "The selection is empty.")
    expression_by_span: dict[tuple[int, int], ast.expr] = {}
    for node in ast.walk(file.tree):
        if isinstance(node, ast.expr):
            expression_by_span.setdefault(
                (file.start_offset(node), file.end_offset(node)), node
            )
    inner_start, inner_end = start, end
    while inner_start < inner_end:
        expression = expression_by_span.get((inner_start, inner_end))
        if expression is not None:
            if not (inner_start == start or is_fully_parenthesized(text[start:end])):
                break
            return _Selection(
                file, parent_map(file.tree), inner_start, inner_end, expression
            )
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
    """The expression must be a value that can be the right side of an assignment, with no binding of its own.

    Its only scope may be that of a lambda without defaults that is the whole expression: creating that runs no code,
    and the lambda reads the variables it captures when it is called, which stays where it was.
    """
    if isinstance(expression, (ast.Starred, ast.Slice)):
        raise _refuse(
            ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
            "A starred item or a slice is not a value.",
            file,
            expression,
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
        if node is expression and _is_lambda_without_defaults(node):
            continue
        if isinstance(node, _NESTED_SCOPE_NODES):
            raise _refuse(
                ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
                "The selection contains a lambda or a comprehension, which is not supported, unless the whole "
                "selection is one lambda without default arguments.",
                file,
                node,
            )


def _is_lambda_without_defaults(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Lambda)
        and not node.args.defaults
        and all(default is None for default in node.args.kw_defaults)
    )


def _check_not_inside_an_expression_python_folds(
    file: SourceFile, parents: dict[int, ast.AST], expression: ast.expr
) -> None:
    """CPython computes `(1000, 2)` once and shares the tuple; with a variable in it, each run builds a new one."""
    if is_inside_an_expression_python_folds(expression, parents):
        raise _refuse(
            ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
            "The selection is part of an expression made only of literals, which Python may compute once when it "
            "compiles, so that every run gives the same object.",
            file,
            expression,
        )


def _check_truth_is_tested_as_often(
    file: SourceFile, parents: dict[int, ast.AST], value: ast.expr, place: ast.expr
) -> None:
    """`if a and b:` tests `a` once; `v = a and b` tests it, and `if v:` tests the `a` it kept again."""
    if truth_tests_would_change(value, place, lambda node: parents.get(id(node))):
        raise _refuse(
            ExtractVariableCodes.TRUTH_TEST_COUNT_CHANGES,
            "The expression is a condition that Python tests by jumping, such as `a and b` or `a < b < c` in an "
            "`if`; assigned to a variable, the operand that decides it would be tested for truth twice.",
            file,
            place,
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
            raise _refuse(
                ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
                "The selection is not in a statement.",
            )
        if isinstance(parent, ast.stmt):
            evaluated_before[:0] = _evaluated_before_in_statement_itself(
                file, parent, child
            )
            return evaluated_before, parent
        evaluated_before[:0] = _evaluated_before_in_expression(file, parent, child)
        child = parent


def _evaluated_before_in_expression(
    file: SourceFile, parent: ast.AST, child: ast.AST
) -> list[ast.AST]:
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
    if isinstance(
        parent,
        (ast.UnaryOp, ast.Await, ast.Yield, ast.YieldFrom, ast.Starred, ast.keyword),
    ):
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
        last_positional = max(
            (file.start_offset(argument) for argument in parent.args), default=-1
        )
        if any(
            file.start_offset(keyword_argument) < last_positional
            for keyword_argument in parent.keywords
        ):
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


def _evaluated_before_in_statement_itself(
    file: SourceFile, statement: ast.stmt, child: ast.AST
) -> list[ast.AST]:
    def not_supported(why: str) -> RefusalError:
        return _refuse(
            ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
            f"The selection {why}. Supported: the value of an expression statement, an assignment, an augmented "
            "assignment, `return`, or `raise`, the condition of an `if` (not `elif`), and the iterable of a `for`.",
            file,
            statement,
        )

    if (
        isinstance(statement, (ast.Expr, ast.Return, ast.Assign))
        and child is statement.value
    ):
        if (
            isinstance(statement, ast.Expr)
            and isinstance(child, ast.Constant)
            and isinstance(child.value, str)
        ):
            raise not_supported("is a string statement, which may be a docstring")
        return []
    if isinstance(statement, ast.AugAssign) and child is statement.value:
        return [statement.target]
    if isinstance(statement, ast.If) and child is statement.test:
        if file.text.startswith("elif", file.start_offset(statement)):
            raise not_supported(
                "is the condition of an `elif`, before which no statement can go"
            )
        return []
    if isinstance(statement, (ast.For, ast.AsyncFor)) and child is statement.iter:
        return []
    if isinstance(statement, ast.Raise):
        return _before(child, [statement.exc, statement.cause])
    if isinstance(statement, (ast.Assign, ast.AugAssign)):
        raise not_supported(
            "is in an assignment target, which is evaluated after the value"
        )
    if isinstance(statement, (ast.While, ast.Assert)):
        raise not_supported(
            "is in a `while` or `assert` condition, which is not evaluated exactly once"
        )
    raise not_supported(
        f"is in a {type(statement).__name__} statement in a position that is not supported"
    )


def _function_of_statement(
    file: SourceFile, parents: dict[int, ast.AST], statement: ast.stmt
) -> ast.AST:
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
# Additional occurrences
# --------------------------------------------------------------------------------------------------------------------


def _additional_occurrences(
    workspace: Workspace,
    selection: _Selection,
    statement: ast.stmt,
    locations: tuple[Location, ...],
) -> list[_Selection]:
    file = selection.file
    block = _block_containing(selection.parents, statement)
    statement_start_offset = file.start_offset(statement)
    selection_function = _function_of_statement(file, selection.parents, statement)
    block_end_offset = file.end_offset(block[-1])
    found = [selection]
    for location in locations:
        if workspace.file(location.file).path != file.path:
            raise RefusalError(
                ExtractVariableCodes.OCCURRENCE_NOT_SUPPORTED,
                "An additional occurrence is in another file.",
                location,
            )
        request = ExtractVariableRequest(
            location.file, location.start, location.end, ""
        )
        occurrence = _locate_expression(request, workspace)
        node = occurrence.expression
        if ast.dump(node) != ast.dump(selection.expression):
            raise _refuse(
                ExtractVariableCodes.OCCURRENCE_NOT_EQUAL,
                "The additional occurrence is not written the same as the selection.",
                file,
                node,
            )
        _check_truth_is_tested_as_often(
            file, occurrence.parents, selection.expression, node
        )
        if any(occurrence.start == other.start for other in found):
            raise _refuse(
                RefusalCodes.INVALID_SELECTION,
                "The same occurrence is given twice.",
                file,
                node,
            )
        if not (
            statement_start_offset <= occurrence.start
            and occurrence.end <= block_end_offset
        ):
            raise _refuse(
                ExtractVariableCodes.OCCURRENCE_NOT_SUPPORTED,
                "The additional occurrence is not in the selection's statement or a later statement of its block, "
                "so the new variable might not be assigned there.",
                file,
                node,
            )
        _check_a_local_can_stand_there(occurrence, selection_function)
        _check_no_comment_is_lost(occurrence)
        found.append(occurrence)
    return found[1:]


def _block_containing(
    parents: dict[int, ast.AST], statement: ast.stmt
) -> list[ast.stmt]:
    for _, value in ast.iter_fields(parents[id(statement)]):
        if isinstance(value, list) and any(item is statement for item in value):
            return value
    raise RefusalError(
        ExtractVariableCodes.STATEMENT_NOT_SUPPORTED, "The statement is not in a block."
    )


def _check_a_local_can_stand_there(
    occurrence: _Selection, selection_function: ast.AST
) -> None:
    def not_supported(why: str) -> RefusalError:
        return _refuse(
            ExtractVariableCodes.OCCURRENCE_NOT_SUPPORTED,
            f"The additional occurrence is {why}, where the new variable would not behave the same.",
            occurrence.file,
            occurrence.expression,
        )

    child: ast.AST = occurrence.expression
    parent = occurrence.parents.get(id(child))
    if is_inside_an_expression_python_folds(occurrence.expression, occurrence.parents):
        raise not_supported(
            "part of a larger expression that Python may compute when it compiles"
        )
    while parent is not None and not isinstance(parent, ast.Module):
        if isinstance(parent, _SOURCE_TEXT_STRING_NODES):
            raise not_supported("in an f-string or template string")
        if isinstance(parent, ast.pattern):
            raise not_supported("in a match pattern")
        if isinstance(parent, ast.AnnAssign) and parent.annotation is child:
            raise not_supported("in an annotation")
        if (
            isinstance(parent, ast.Expr)
            and child is occurrence.expression
            and isinstance(child, ast.Constant)
        ):
            raise not_supported("a whole statement")
        if parent is selection_function:
            return
        if isinstance(parent, (*_NESTED_SCOPE_NODES, ast.ClassDef, *_FUNCTION_NODES)):
            raise not_supported("in a nested function, lambda, class, or comprehension")
        child, parent = parent, occurrence.parents.get(id(parent))


def _check_no_comment_is_lost(occurrence: _Selection) -> None:
    replaced_text = occurrence.file.text[occurrence.start : occurrence.end]
    tokens = tokenize.generate_tokens(io.StringIO(f"({replaced_text})").readline)
    if any(token.type == tokenize.COMMENT for token in tokens):
        raise _refuse(
            ExtractVariableCodes.COMMENT_WOULD_BE_LOST,
            "The additional occurrence contains a comment, which replacing it would delete.",
            occurrence.file,
            occurrence.expression,
        )


def _one_value_can_serve_every_occurrence(
    stability: "_Stability", expression: ast.expr
) -> bool:
    """Whether each occurrence would have got the same value, and the same object, as the one evaluation gives."""
    if isinstance(expression, ast.Name):
        return stability.is_stable(
            expression
        ) and not stability.is_assigned_from_the_statement_on(expression)
    return _is_constant_that_python_makes_once(expression)


def _check_fewer_evaluations_are_allowed(
    stability: "_Stability", selection: _Selection, is_allowed: bool
) -> None:
    """Even when allowed, a local that the function assigns again would leave a later occurrence with an old value."""
    reads_a_reassigned_local = any(
        isinstance(node, ast.Name) and stability.is_assigned_from_the_statement_on(node)
        for node in ast.walk(selection.expression)
    )
    if is_allowed and not reads_a_reassigned_local:
        return
    raise _refuse(
        ExtractVariableCodes.EXPRESSION_NOT_STABLE,
        "Additional occurrences are replaced for a literal (a number, string, bytes, True, False, None, ..., or a "
        "tuple of these) or a name that nothing can rebind; anything else may give another value or object each "
        "time it is evaluated, which allowFewerEvaluations accepts unless the function assigns a local that the "
        "expression reads from the selection's statement on.",
        selection.file,
        selection.expression,
    )


def _is_constant_that_python_makes_once(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return isinstance(node.operand, ast.Constant) and type(node.operand.value) in (
            int,
            float,
            complex,
        )
    if isinstance(node, ast.Tuple):
        return all(_is_constant_that_python_makes_once(item) for item in node.elts)
    return False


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
        elif (isinstance(inner, ast.ExceptHandler) and inner.name) or (
            isinstance(inner, (ast.MatchAs, ast.MatchStar)) and inner.name
        ):
            names.add(inner.name)
        elif isinstance(inner, ast.MatchMapping) and inner.rest:
            names.add(inner.rest)
        elif hasattr(ast, "TypeVar") and isinstance(
            inner, (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)
        ):
            names.add(inner.name)
    return names


def _check_name_is_unused(file: SourceFile, function: ast.AST, new_name: str) -> None:
    """A new local must not capture, shadow, or merge with any name that the function or code nested in it uses."""
    names = _names_bound_or_used_in(function)
    private_names = [
        name for name in names if name.startswith("__") and not name.endswith("__")
    ]
    mangled_form_of_a_private_name = new_name.startswith("_") and any(
        new_name.endswith(name) for name in private_names
    )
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

    Stable are literals, lambdas without defaults, tuples and lists of stable items, and names that are bound and
    that nothing in between can rebind: a local of the function that is assigned before the statement and is never deleted or assigned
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
        if isinstance(node, ast.Constant) or _is_lambda_without_defaults(node):
            return True
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return isinstance(node.operand, ast.Constant) and type(
                node.operand.value
            ) in (int, float, complex)
        if isinstance(node, (ast.Tuple, ast.List)):
            return all(
                not isinstance(item, ast.Starred) and self.is_stable(item)
                for item in node.elts
            )
        if isinstance(node, ast.Name):
            occurrences = self.bindings.module_of_file(
                self.file.path
            ).occurrences_of_node(node)
            if len(occurrences) != 1 or occurrences[0].alternatives:
                return False
            return self._is_stable_name(occurrences[0])
        return False

    def is_assigned_from_the_statement_on(self, node: ast.Name) -> bool:
        """Whether the node is a local of the function that is written at or after the statement."""
        symbol = (
            self.bindings.module_of_file(self.file.path)
            .occurrences_of_node(node)[0]
            .symbol
        )
        if (
            symbol.scope != self.function_scope.path
            or symbol.kind is not SymbolKind.BINDING
        ):
            return False
        statement_offset = self.file.start_offset(self.statement)
        return any(
            o.role not in (OccurrenceRole.READ, OccurrenceRole.PARAMETER)
            and o.start_offset >= statement_offset
            for o in self.bindings.occurrences_of(symbol)
        )

    def _is_stable_name(self, occurrence: Occurrence) -> bool:
        symbol = occurrence.symbol
        if (
            symbol.kind is SymbolKind.BINDING
            and symbol.scope == self.function_scope.path
        ):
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
            if occurrence.role in (
                OccurrenceRole.NONLOCAL_DECLARATION,
                OccurrenceRole.GLOBAL_DECLARATION,
            ):
                return False
            if (
                occurrence.role is not OccurrenceRole.READ
                and occurrence.scope is not self.function_scope
            ):
                return False
        if any(
            occurrence.role is OccurrenceRole.PARAMETER for occurrence in occurrences
        ):
            return True
        targets = {id(o.node) for o in occurrences if o.role is OccurrenceRole.WRITE}
        return any(
            isinstance(earlier, ast.Assign)
            and _assigns_one_of(earlier.targets, targets)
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
                    earlier.extend(
                        value[: next(i for i, item in enumerate(value) if item is node)]
                    )
            node = parent
        return earlier

    def _is_global_bound_once_before_function(self, symbol: Symbol) -> bool:
        if self.bindings.global_may_be_rebound_elsewhere(symbol):
            return False
        occurrences = self.bindings.occurrences_of(symbol)
        if any(
            o.role in (OccurrenceRole.DELETE, OccurrenceRole.GLOBAL_DECLARATION)
            for o in occurrences
        ):
            return False
        binding_occurrences = self.bindings.binding_occurrences_of(symbol)
        if (
            len(binding_occurrences) != 1
            or binding_occurrences[0].role not in _GLOBAL_BINDING_ROLES_THAT_RUN_ONCE
        ):
            return False
        binding = binding_occurrences[0]
        if binding.file != self.file.path or binding.scope.parent is not None:
            return False
        module_body = self.file.tree.body
        binding_statement = _top_level_statement_of(self.parents, binding.node)
        function_statement = _top_level_statement_of(
            self.parents, self.function_scope.node
        )
        if binding_statement is None or function_statement is None:
            return False
        if binding.role is OccurrenceRole.WRITE and not (
            isinstance(binding_statement, ast.Assign)
            and _assigns_one_of(binding_statement.targets, {id(binding.node)})
        ):
            return False
        if (
            binding.role is OccurrenceRole.DEFINITION
            and binding.node is not binding_statement
        ):
            return False
        binding_index = next(
            i for i, s in enumerate(module_body) if s is binding_statement
        )
        function_index = next(
            i for i, s in enumerate(module_body) if s is function_statement
        )
        return binding_index < function_index

    def _is_builtin_never_replaced(self, symbol: Symbol) -> bool:
        module_global = Symbol(
            SymbolKind.BINDING, self.file.module_key, (), symbol.name
        )
        if self.bindings.occurrences_of(
            module_global
        ) or self.bindings.global_may_be_rebound_elsewhere(module_global):
            return False
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if (
                    isinstance(node, ast.Attribute)
                    and node.attr == symbol.name
                    and not isinstance(node.ctx, ast.Load)
                ):
                    return False
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in ("setattr", "delattr")
                ):
                    return False
        return True


def _assigns_one_of(targets: list[ast.expr], target_node_ids: set[int]) -> bool:
    """Whether a name among the targets (also inside tuples, lists, and starred targets) is one of the nodes."""
    for target in targets:
        if isinstance(target, ast.Name) and id(target) in target_node_ids:
            return True
        if isinstance(target, (ast.Tuple, ast.List)) and _assigns_one_of(
            target.elts, target_node_ids
        ):
            return True
        if isinstance(target, ast.Starred) and _assigns_one_of(
            [target.value], target_node_ids
        ):
            return True
    return False


def _top_level_statement_of(
    parents: dict[int, ast.AST], node: ast.AST
) -> ast.stmt | None:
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


def _edits(
    workspace: Workspace,
    selection: _Selection,
    statement: ast.stmt,
    additional: list[_Selection],
    new_name: str,
):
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
        value_offset=line_start
        + len(indentation)
        + len(new_name)
        + len(" = ")
        + len(opening),
        inserted_length=len(inserted),
    )
    edits = [
        workspace.edit(file.path, line_start, line_start, inserted),
    ]
    for replaced in sorted(
        (selection, *additional), key=lambda occurrence: occurrence.start
    ):
        text_to_write = new_name
        if replaced.start > 0 and ("a" + text[replaced.start - 1]).isidentifier():
            text_to_write = " " + text_to_write
        if replaced.end < len(text) and ("a" + text[replaced.end]).isidentifier():
            text_to_write += " "
        edits.append(
            workspace.edit(file.path, replaced.start, replaced.end, text_to_write)
        )
    return edits, layout


def _check_new_bindings(
    before: WorkspaceBindings,
    after: WorkspaceBindings,
    selection: _Selection,
    additional: list[_Selection],
    layout: _Layout,
    new_symbol: Symbol,
) -> None:
    """The copied names bind as they did, and the new name is one new local, written once and read where replaced."""
    path = selection.file.path

    def failed(message: str) -> RefusalError:
        return RefusalError(RefusalCodes.INTERNAL_VERIFICATION_FAILED, message)

    after_by_start: dict[tuple[int, OccurrenceRole], list[Occurrence]] = {}
    for occurrence in after.occurrences_in_file(path):
        after_by_start.setdefault(
            (occurrence.start_offset, occurrence.role), []
        ).append(occurrence)

    def symbol_in_the_copy(symbol: Symbol) -> Symbol:
        """A parameter of a selected lambda belongs to the scope of the copied lambda."""
        if symbol.module != selection.file.module_key:
            return symbol
        scope = []
        for key in symbol.scope:
            if selection.start <= key.start_offset < selection.end:
                offset_in_selection = key.start_offset - selection.start
                key = replace(
                    key, start_offset=layout.value_offset + offset_in_selection
                )
            scope.append(key)
        return replace(symbol, scope=tuple(scope))

    copied = [
        o
        for o in before.occurrences_in_file(path)
        if selection.start <= o.start_offset and o.end_offset <= selection.end
    ]
    for old in copied:
        new_start = layout.value_offset + (old.start_offset - selection.start)
        candidates = after_by_start.get((new_start, old.role), [])
        if len(candidates) != 1:
            raise failed(f"{old.source_name} in the new assignment has no counterpart.")
        new = candidates[0]
        if (new.symbol, new.alternatives, after.origin_of(new.symbol)) != (
            symbol_in_the_copy(old.symbol),
            tuple(symbol_in_the_copy(symbol) for symbol in old.alternatives),
            symbol_in_the_copy(before.origin_of(old.symbol)),
        ):
            raise failed(
                f"{old.source_name} binds to something else in the new assignment."
            )
    inserted_end = layout.insertion_offset + layout.inserted_length
    inserted_occurrences = [
        o
        for o in after.occurrences_in_file(path)
        if layout.insertion_offset <= o.start_offset < inserted_end
    ]
    if len(inserted_occurrences) != len(copied) + 1:
        raise failed("The new assignment has names that the selection did not have.")
    write = after_by_start.get((layout.target_offset, OccurrenceRole.WRITE), [])
    reads = [
        o for o in after.occurrences_of(new_symbol) if o.role is OccurrenceRole.READ
    ]
    if (
        len(write) != 1
        or write[0].symbol != new_symbol
        or len(reads) != 1 + len(additional)
    ):
        raise failed(
            "The new variable is not one local of the function, written and then read."
        )
    if len(after.occurrences_of(new_symbol)) != 1 + len(reads) or any(
        read.alternatives for read in reads
    ):
        raise failed("The new variable is used somewhere else too.")


def _add_variable_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--new-name", required=True)
    command.add_argument(
        "--also",
        action="append",
        metavar="RANGE",
        help="a later occurrence of the same literal or name to replace with the variable; may be repeated",
    )
    command.add_argument(
        "--allow-fewer-evaluations",
        action="store_true",
        help="replace --also occurrences of any expression, which can change what the program does",
    )


def _variable_request_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> ExtractVariableRequest:
    also = tuple(
        Location(location.file, *parse_range(text)) for text in arguments.also or ()
    )
    return ExtractVariableRequest(
        location.file,
        location.start,
        location.end,
        arguments.new_name,
        location.selection_pattern,
        also,
        arguments.allow_fewer_evaluations,
    )


DESCRIPTOR = RefactoringDescriptor(
    name="extract-variable",
    help="assign an expression to a new variable just before its statement",
    location_kind=OverRange("the expression"),
    request_class=ExtractVariableRequest,
    run=extract_variable,
    request_from_options=lambda location, options: ExtractVariableRequest(
        location.file,
        location.start,
        location.end,
        required_name(options, "newName"),
        location.selection_pattern,
        locations_from_json(options.get("additionalOccurrences", [])),
        allow_fewer_evaluations_from_options(options),
    ),
    add_command_line_options=_add_variable_options,
    request_from_command_line=_variable_request_from_command_line,
)
