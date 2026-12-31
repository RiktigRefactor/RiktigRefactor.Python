"""Deliberately naive implementations of each refactoring, used to check that edge-case tests can fail.

A case with `"naiveShouldFail": true` passes only if the program that results from the naive implementation
fails (or does not compile). Each function returns the new text of every file it changes, keyed by path
relative to the workspace root, or raises `NotImplementedError` until its agent fills it in.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from collections.abc import Callable

from unparsing import source_segment, unparse

from riktigrefactor import syntax_trees
from riktigrefactor.batch import BatchAction
from riktigrefactor.extract_iife import extract_iife, locate_selection
from riktigrefactor.extract_method import extract_method
from riktigrefactor.override_markers import SPELLING
from riktigrefactor.protocol import (
    AddOverrideMarkerRequest,
    AddTypeAnnotationRequest,
    AnnotationRequest,
    ChainExclusiveIfsRequest,
    ChangeCommentRequest,
    ChangeTypeAnnotationRequest,
    CollapseElseIfRequest,
    ConsolidateDuplicateConditionalFragmentsRequest,
    ConvertToInstanceMethodRequest,
    ExpandElseIfRequest,
    ExtractConstantRequest,
    ExtractGeneratorRequest,
    ExtractIifeRequest,
    ExtractMethodRequest,
    ExtractObjectFromArgumentsRequest,
    ExtractVariableRequest,
    InlineFunctionRequest,
    InlineVariableRequest,
    IntroduceEmptyConditionalRequest,
    IntroduceGuardClauseRequest,
    IntroduceParameterRequest,
    JoinNestedIfsRequest,
    MakeMethodStaticRequest,
    MoveStatementIntoBranchesRequest,
    MoveStaticMemberRequest,
    MoveToModuleLevelRequest,
    MoveToModuleRequest,
    Position,
    RefusalError,
    RemoveCommentRequest,
    RemoveDeadAssignmentRequest,
    RemoveEmptyConditionalRequest,
    RemoveUnusedImportRequest,
    RemoveUnusedReturnedValueRequest,
    RenameRequest,
    ReorderParametersRequest,
    ReplaceConditionWithKnownValueRequest,
    ReplaceDuplicateFunctionRequest,
    ReplaceParameterWithValueRequest,
    ReturnFromEachBranchRequest,
    SimplifyConstantConditionRequest,
    SplitAndConditionRequest,
    SplitVariableRequest,
    Success,
    TextEdit,
    UnrollLoopRequest,
)
from riktigrefactor.rename import plan_rename
from riktigrefactor.workspace import SourceFile, Workspace


def naive_rename(workspace: Workspace, request: RenameRequest) -> dict[str, str]:
    """Textually replaces every identifier token that has the same spelling as the one at the cursor, in every file."""
    source = workspace.file(request.file)
    cursor = source.offset_of_position(request.position)
    old_spelling = None
    for token in _name_tokens(source):
        start = source.offset_of_position(Position(*_one_based(token.start)))
        if start <= cursor <= start + len(token.string):
            old_spelling = token.string
    if old_spelling is None:
        raise NotImplementedError("the cursor is not on an identifier")
    changed = {}
    for path, file in workspace.files.items():
        pieces = []
        copied_up_to = 0
        for token in _name_tokens(file):
            if token.string != old_spelling:
                continue
            start = file.offset_of_position(Position(*_one_based(token.start)))
            pieces.append(file.text[copied_up_to:start])
            pieces.append(request.new_name)
            copied_up_to = start + len(token.string)
        if pieces:
            pieces.append(file.text[copied_up_to:])
            changed[path] = "".join(pieces)
    return changed


def _name_tokens(file) -> list[tokenize.TokenInfo]:
    return [
        token
        for token in tokenize.generate_tokens(io.StringIO(file.text).readline)
        if token.type == tokenize.NAME
    ]


def _one_based(token_start: tuple[int, int]) -> tuple[int, int]:
    return token_start[0], token_start[1] + 1


def _naive_call_statement(selection, enclosing: ast.AST, call: str) -> str:
    """Returns the call when the selection holds a `return` and ends the body of its function, in any kind of function."""
    ends_the_function = (
        isinstance(enclosing, (ast.FunctionDef, ast.AsyncFunctionDef))
        and bool(selection.statements)
        and selection.statements[-1] is enclosing.body[-1]
    )
    has_return = any(
        isinstance(node, ast.Return)
        for statement in selection.statements
        for node in ast.walk(statement)
    )
    return f"return {call}" if ends_the_function and has_return else call


def naive_extract_iife(
    workspace: Workspace, request: ExtractIifeRequest
) -> dict[str, str]:
    """Wraps the selection in a lambda or def that is passed every local it reads, returns nothing, and checks nothing.

    An expression becomes `(lambda a, b: <expr>)(a, b)` and statements become `def _extracted1(a, b): ...` followed by
    `_extracted1(a, b)`, or by `return _extracted1(a, b)` when they hold a `return` at the end of the function: reads
    are passed, but writes are lost, and no precondition is checked. For all occurrences, a variable takes the place of
    the function.
    """
    if request.all_occurrences:
        return naive_extract_variable(workspace, request)
    selection = locate_selection(request, workspace)
    text = selection.file.text
    parents = selection.parents
    enclosing: ast.AST | None = parents.get(id(selection.anchor))
    while enclosing is not None and not isinstance(
        enclosing, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.Module)
    ):
        enclosing = parents.get(id(enclosing))
    assert enclosing is not None
    local_names = {
        n.id
        for n in ast.walk(enclosing)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    }
    local_names |= {n.arg for n in ast.walk(enclosing) if isinstance(n, ast.arg)}
    roots = (
        list(selection.statements) if selection.statements else [selection.expression]
    )
    parameters: list[str] = []
    for root in roots:
        for node in ast.walk(root):
            if (
                isinstance(node, ast.Name)
                and node.id in local_names
                and node.id not in parameters
            ):
                parameters.append(node.id)
    arguments = ", ".join(parameters)
    path = selection.file.path
    if selection.expression is not None:
        body = text[selection.start : selection.end]
        if isinstance(selection.expression, ast.Tuple):
            body = f"({body})"
        replacement = f"(lambda {arguments}: {body})({arguments})"
        return {path: text[: selection.start] + replacement + text[selection.end :]}
    prefix = text[text.rfind("\n", 0, selection.start) + 1 : selection.start]
    first, *rest = text[selection.start : selection.end].split("\n")
    body = first + "".join(
        "\n" + ("    " + line if line.strip() else line) for line in rest
    )
    call = _naive_call_statement(selection, enclosing, f"_extracted1({arguments})")
    replacement = f"def _extracted1({arguments}):\n{prefix}    {body}\n{prefix}{call}"
    return {path: text[: selection.start] + replacement + text[selection.end :]}


def naive_extract_method(
    workspace: Workspace, request: ExtractMethodRequest
) -> dict[str, str]:
    """Moves the selection into a function after the module-level statement that holds it, checking nothing.

    The function is passed every local of the enclosing function that the selection names. An expression is returned,
    but the writes of statements are lost, and the function does not exist while that module-level statement runs.
    """
    selection = locate_selection(request, workspace)
    file = selection.file
    text = file.text
    parents = selection.parents
    enclosing: ast.AST | None = parents.get(id(selection.anchor))
    while enclosing is not None and not isinstance(
        enclosing, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.Module)
    ):
        enclosing = parents.get(id(enclosing))
    assert enclosing is not None
    local_names = {
        n.id
        for n in ast.walk(enclosing)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    }
    local_names |= {n.arg for n in ast.walk(enclosing) if isinstance(n, ast.arg)}
    roots = (
        list(selection.statements) if selection.statements else [selection.expression]
    )
    parameters: list[str] = []
    for root in roots:
        for node in ast.walk(root):
            if (
                isinstance(node, ast.Name)
                and node.id in local_names
                and node.id not in parameters
            ):
                parameters.append(node.id)
    arguments = ", ".join(parameters)
    top: ast.AST = selection.anchor
    while not isinstance(parents.get(id(top)), ast.Module):
        top = parents[id(top)]
    insert_at = file.end_offset(top)
    selected = text[selection.start : selection.end]
    if selection.expression is not None:
        body = f"    return ({selected})"
    else:
        prefix = text[text.rfind("\n", 0, selection.start) + 1 : selection.start]
        body = "\n".join(
            "    " + (line[len(prefix) :] if line.startswith(prefix) else line)
            for line in (prefix + selected).split("\n")
        )
    definition = f"\n\ndef {request.new_name}({arguments}):\n{body}\n"
    call = _naive_call_statement(
        selection, enclosing, f"{request.new_name}({arguments})"
    )
    return {
        file.path: text[: selection.start]
        + call
        + text[selection.end : insert_at]
        + definition
        + text[insert_at:]
    }


def _spans_to_replace(
    file: SourceFile,
    request: ExtractVariableRequest | ExtractConstantRequest,
    start: int,
    end: int,
) -> list[tuple[int, int]]:
    """The selection and the given occurrences, or, for all of them, the same text wherever it is after the selection
    and not assigned."""
    if request.all_occurrences:
        selected = re.escape(file.text[start:end])
        as_whole_word = rf"(?<!\w){selected}(?!\w)(?! (?:[-+*]|:)?= )"
        return [
            match.span()
            for match in re.finditer(as_whole_word, file.text)
            if match.start() >= start
        ]
    return [(start, end)] + [
        (file.offset_of_position(location.start), file.offset_of_position(location.end))
        for location in request.additional_occurrences
    ]


def naive_extract_variable(
    workspace: Workspace, request: ExtractVariableRequest
) -> dict[str, str]:
    """Writes `name = <selected text>` above the line of the innermost statement around the selection, and the name over
    the selected and additional text, checking nothing."""
    file = workspace.file(request.file)
    text = file.text
    start = file.offset_of_position(request.start)
    end = file.offset_of_position(request.end)
    statement = min(
        (
            node
            for node in ast.walk(file.tree)
            if isinstance(node, ast.stmt)
            and file.start_offset(node) <= start
            and end <= file.end_offset(node)
        ),
        key=lambda node: file.end_offset(node) - file.start_offset(node),
    )
    line_start = text.rfind("\n", 0, file.start_offset(statement)) + 1
    indentation = text[line_start : file.start_offset(statement)]
    indentation = indentation[: len(indentation) - len(indentation.lstrip(" \t"))]
    assignment = f"{indentation}{request.new_name} = {text[start:end]}\n"
    spans = _spans_to_replace(file, request, start, end)
    for span_start, span_end in sorted(spans, reverse=True):
        text = text[:span_start] + request.new_name + text[span_end:]
    return {file.path: text[:line_start] + assignment + text[line_start:]}


def naive_move_to_module_level(
    workspace: Workspace, request: MoveToModuleLevelRequest
) -> dict[str, str]:
    """Moves the nested function at the cursor to the end of the module, dedented, checking nothing."""
    file = workspace.file(request.file)
    function = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.FunctionDef) and node.lineno == request.position.line
    )
    lines = file.text.splitlines(keepends=True)
    body = lines[function.lineno - 1 : function.end_lineno]
    moved = "".join(line[function.col_offset :] for line in body)
    remaining = lines[: function.lineno - 1] + lines[function.end_lineno :]
    first_statement_after_imports = next(
        n for n in file.tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))
    )
    insert_at = first_statement_after_imports.lineno - 1
    return {
        file.path: "".join(remaining[:insert_at])
        + moved
        + "".join(remaining[insert_at:])
    }


def naive_remove_dead_assignment(
    workspace: Workspace, request: RemoveDeadAssignmentRequest
) -> dict[str, str]:
    """Deletes the line at the cursor, checking nothing."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    del lines[request.position.line - 1]
    return {file.path: "".join(lines)}


def naive_inline_variable(
    workspace: Workspace, request: InlineVariableRequest
) -> dict[str, str]:
    """Writes the assigned text in place of every later load of the name, and deletes the assignment's line."""
    file = workspace.file(request.file)
    assignment = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.Assign) and node.lineno == request.position.line
    )
    name = assignment.targets[0].id
    value = source_segment(file.text, assignment.value)
    lines = file.text.splitlines(keepends=True)
    loads = [
        n
        for n in ast.walk(file.tree)
        if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load)
    ]
    for load in sorted(loads, key=lambda n: (n.lineno, n.col_offset), reverse=True):
        line = lines[load.lineno - 1]
        lines[load.lineno - 1] = (
            line[: load.col_offset] + value + line[load.end_col_offset :]
        )
    del lines[assignment.lineno - 1]
    return {file.path: "".join(lines)}


def naive_split_variable(
    workspace: Workspace, request: SplitVariableRequest
) -> dict[str, str]:
    """Renames the assignment's target and every later load of the name in the same function, checking nothing."""
    file = workspace.file(request.file)
    assignment = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.Assign)
        and node.lineno == request.position.line
        and node.targets[0].col_offset == request.position.column - 1
    )
    name = assignment.targets[0].id
    function = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.lineno <= assignment.lineno <= node.end_lineno
        and not any(
            isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef))
            and inner is not node
            and inner.lineno <= assignment.lineno <= inner.end_lineno
            for inner in ast.walk(node)
        )
    )
    after = (assignment.end_lineno, assignment.end_col_offset)
    renamed = [assignment.targets[0]] + [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Name)
        and node.id == name
        and isinstance(node.ctx, ast.Load)
        and (node.lineno, node.col_offset) >= after
    ]
    lines = file.text.splitlines(keepends=True)
    for node in sorted(renamed, key=lambda n: (n.lineno, n.col_offset), reverse=True):
        line = lines[node.lineno - 1].encode()
        lines[node.lineno - 1] = (
            line[: node.col_offset]
            + request.new_name.encode()
            + line[node.end_col_offset :]
        ).decode()
    return {file.path: "".join(lines)}


def naive_return_from_each_branch(
    workspace: Workspace, request: ReturnFromEachBranchRequest
) -> dict[str, str]:
    """Writes `return` for `name =` at the end of each branch of the `if` before `return name`, and deletes the return.

    It checks nothing: not that every branch assigns, nor what else could see the variable.
    """
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    for parent in ast.walk(file.tree):
        for block in (
            value for _, value in ast.iter_fields(parent) if isinstance(value, list)
        ):
            for previous, statement in zip(block, block[1:]):
                if isinstance(statement, ast.Return) and isinstance(
                    statement.value, ast.Name
                ):
                    if isinstance(previous, ast.If):
                        for end in _ends_of_branches(previous):
                            line = lines[end.lineno - 1]
                            lines[end.lineno - 1] = line.replace(
                                f"{statement.value.id} = ", "return ", 1
                            )
                        del lines[statement.lineno - 1]
                        return {file.path: "".join(lines)}
    raise NotImplementedError("no `return name` after an `if` statement")


def _ends_of_branches(if_statement: ast.If) -> list[ast.stmt]:
    ends = [if_statement.body[-1]]
    if len(if_statement.orelse) == 1 and isinstance(if_statement.orelse[0], ast.If):
        return ends + _ends_of_branches(if_statement.orelse[0])
    return ends + if_statement.orelse[-1:]


def naive_replace_parameter_with_value(
    workspace: Workspace, request: ReplaceParameterWithValueRequest
) -> dict[str, str]:
    """Deletes the parameter at the cursor and the argument at that position (or keyword) of every call by the
    function's name, then assigns the first call's argument first in the body, checking nothing."""
    file = workspace.file(request.file)
    function, index, parameter = next(
        (node, index, parameter)
        for node in ast.walk(file.tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for index, parameter in enumerate(node.args.args)
        if parameter.lineno == request.position.line
        and parameter.col_offset
        <= request.position.column - 1
        < parameter.end_col_offset
    )
    edits: dict[str, list[tuple[int, int, str]]] = {
        path: [] for path in workspace.files
    }
    value = None
    for path, other_file in workspace.files.items():
        for call in ast.walk(other_file.tree):
            callee = getattr(call, "func", None)
            if getattr(callee, "id", getattr(callee, "attr", None)) != function.name:
                continue
            matching = [
                keyword for keyword in call.keywords if keyword.arg == parameter.arg
            ]
            if matching:
                argument = matching[0]
            elif index < len(call.args):
                argument = call.args[index]
            else:
                continue
            if value is None:
                value = source_segment(
                    other_file.text,
                    argument.value if isinstance(argument, ast.keyword) else argument,
                )
            edits[path].append(
                _naive_deletion(other_file.text, [*call.args, *call.keywords], argument)
            )
    edits[file.path].append(_naive_deletion(file.text, function.args.args, parameter))
    first = function.body[0]
    insert_at = _naive_offset(file.text, first.lineno, 0)
    edits[file.path].append(
        (insert_at, insert_at, " " * first.col_offset + f"{parameter.arg} = {value}\n")
    )
    changed = {}
    for path, file_edits in edits.items():
        if file_edits:
            text = workspace.files[path].text
            for start, end, replacement in sorted(file_edits, reverse=True):
                text = text[:start] + replacement + text[end:]
            changed[path] = text
    return changed


def naive_introduce_parameter(
    workspace: Workspace, request: IntroduceParameterRequest
) -> dict[str, str]:
    """Adds the parameter to the function around the selection, and the text of the selection to every call by its name."""
    file = workspace.file(request.file)
    start = file.offset_of_position(request.start)
    end = file.offset_of_position(request.end)
    text = file.text[start:end]
    tree = syntax_trees.parse(file.text[:start] + request.new_name + file.text[end:])
    line = request.start.line
    function = max(
        (
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.lineno <= line
        ),
        key=lambda node: node.lineno,
    )
    function.args.args.append(ast.arg(request.new_name, None))
    if function.args.defaults or request.use_default_value:
        function.args.defaults.append(ast.parse(f"({text})", mode="eval").body)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and getattr(node.func, "id", None) == function.name
            and not request.use_default_value
        ):
            node.args.append(ast.parse(f"({text})", mode="eval").body)
    return {file.path: unparse(tree) + "\n"}


def naive_remove_unused_returned_value(
    workspace: Workspace, request: RemoveUnusedReturnedValueRequest
) -> dict[str, str]:
    """Drops the element at the cursor's place from every tuple that the file returns, and from every tuple of targets."""
    file = workspace.file(request.file)
    offset = file.offset_of_position(request.position)
    tree = syntax_trees.parse(file.text)
    index = next(
        index
        for node in ast.walk(file.tree)
        if isinstance(node, (ast.Tuple, ast.List))
        for index, item in enumerate(node.elts)
        if file.start_offset(item) <= offset < file.end_offset(item)
    )

    def without_the_element(node: ast.expr) -> ast.expr:
        if not isinstance(node, (ast.Tuple, ast.List)) or index >= len(node.elts):
            return node
        del node.elts[index]
        return node.elts[0] if len(node.elts) == 1 else node

    for node in ast.walk(tree):
        if isinstance(node, ast.Return) and node.value is not None:
            node.value = without_the_element(node.value)
        elif isinstance(node, ast.Assign):
            node.targets = [without_the_element(target) for target in node.targets]
    return {file.path: unparse(tree) + "\n"}


def naive_add_override_marker(
    workspace: Workspace, request: AddOverrideMarkerRequest
) -> dict[str, str]:
    """Writes `@override` above the method at the cursor, or above each of the class, on top of its other decorators, and the
    import at the start of the file, as another file has it or else from `typing`, unless the file has the word already.
    """
    file = workspace.file(request.file)
    cursor = file.offset_of_position(request.position)
    name = re.match(r"\w+", file.text[cursor:]).group()
    tree = syntax_trees.parse(file.text)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for method in node.body:
                if name in (node.name, getattr(method, "name", None)) and hasattr(
                    method, "decorator_list"
                ):
                    method.decorator_list.insert(0, ast.Name(SPELLING, ast.Load()))
    if "from _override import override\n\n\nclass" not in file.text:
        imports = [
            line
            for path, other in sorted(workspace.files.items())
            for line in other.text.splitlines()
            if path != file.path and re.match(r"from \S+ import override\b", line)
        ]
        tree.body[:0] = ast.parse([*imports, "from typing import override"][0]).body
    return {file.path: unparse(tree) + "\n"}


def naive_add_type_annotation(
    workspace: Workspace, request: AddTypeAnnotationRequest
) -> dict[str, str]:
    """Writes the type at the parameter or function with the name at the cursor, or `-> None`, checking nothing."""
    file = workspace.file(request.file)
    cursor = file.offset_of_position(request.position)
    name = re.match(r"\w+", file.text[cursor:]).group()
    types = dict(request.types) or {name: request.type or "None"}
    tree = syntax_trees.parse(file.text)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            text = types.get("return", types.get(name))
            node.returns = ast.parse(text, mode="eval").body
        elif isinstance(node, ast.arg) and node.arg in types:
            node.annotation = ast.parse(types[node.arg], mode="eval").body
        for field in ("body", "orelse"):
            statements = getattr(node, field, None)
            if isinstance(statements, list):
                statements[:] = [
                    ast.AnnAssign(
                        one.targets[0],
                        ast.parse(request.type, mode="eval").body,
                        one.value,
                        int(isinstance(one.targets[0], ast.Name)),
                    )
                    if isinstance(one, ast.Assign)
                    and name
                    in (
                        getattr(one.targets[0], "id", None),
                        getattr(one.targets[0], "attr", None),
                    )
                    else one
                    for one in statements
                ]
    _naive_add_type_imports(tree, request)
    return {file.path: unparse(tree) + "\n"}


def _naive_add_type_imports(tree: ast.Module, request: AnnotationRequest) -> None:
    """Adds them at the top, under a new `if TYPE_CHECKING:`."""
    if request.type_imports:
        source = "from typing import TYPE_CHECKING\nif TYPE_CHECKING: pass"
        added = ast.parse(source).body
        added[1].body = [ast.parse(text).body[0] for text in request.type_imports]
        tree.body[:0] = added


def naive_change_type_annotation(
    workspace: Workspace, request: ChangeTypeAnnotationRequest
) -> dict[str, str]:
    """Replaces the types of everything with the name at the cursor, or of the parameters of `types`, checking nothing."""
    file = workspace.file(request.file)
    cursor = file.offset_of_position(request.position)
    name = re.match(r"\w+", file.text[cursor:]).group()
    types = dict(request.types) or {name: request.type}
    tree = syntax_trees.parse(file.text)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            text = types.get("return", types.get(name))
            node.returns = ast.parse(text, mode="eval").body
        elif isinstance(node, ast.arg) and node.arg in types:
            node.annotation = ast.parse(types[node.arg], mode="eval").body
        elif isinstance(node, ast.AnnAssign) and name in (
            getattr(node.target, "id", None),
            getattr(node.target, "attr", None),
        ):
            node.annotation = ast.parse(request.type, mode="eval").body
    _naive_add_type_imports(tree, request)
    return {file.path: unparse(tree) + "\n"}


def naive_reorder_parameters(
    workspace: Workspace, request: ReorderParametersRequest
) -> dict[str, str]:
    """Sorts the parameters of every function with the name at the cursor, and the positional arguments of every call
    by that name, into the new order, checking nothing."""
    file = workspace.file(request.file)
    cursor = file.offset_of_position(request.position)
    name = re.match(r"\w+", file.text[cursor:]).group()
    functions = [
        node
        for other in workspace.files.values()
        for node in ast.walk(other.tree)
        if getattr(node, "name", None) == name and hasattr(node, "args")
    ]
    arguments = functions[0].args
    old_order = [p.arg for p in [*arguments.posonlyargs, *arguments.args]]
    place = {name: index for index, name in enumerate(request.parameters)}.get

    class Rewrite(ast.NodeTransformer):
        def visit_FunctionDef(self, node):
            self.generic_visit(node)
            if node.name == name:
                parameters = node.args
                positional = [*parameters.posonlyargs, *parameters.args]
                without_default = len(positional) - len(parameters.defaults)
                defaults = dict(zip(positional[without_default:], parameters.defaults))
                for group in (parameters.posonlyargs, parameters.args):
                    group.sort(key=lambda p: place(p.arg, -1))
                parameters.defaults = [
                    defaults[p]
                    for p in [*parameters.posonlyargs, *parameters.args]
                    if p in defaults
                ]
            return node

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Call(self, node):
            self.generic_visit(node)
            if name in (getattr(node.func, "id", None), getattr(node.func, "attr", 0)):
                count = len(old_order)
                passed = sorted(
                    zip(old_order, node.args), key=lambda pair: place(pair[0], -1)
                )
                node.args = [argument for _, argument in passed] + node.args[count:]
            return node

    return {
        path: unparse(Rewrite().visit(syntax_trees.parse(other.text)))
        for path, other in workspace.files.items()
    }


def _naive_offset(text: str, line: int, column: int) -> int:
    return (
        sum(len(each) for each in text.splitlines(keepends=True)[: line - 1]) + column
    )


def _naive_deletion(
    text: str, elements: list[ast.AST], element: ast.AST
) -> tuple[int, int, str]:
    """Deletes the element up to the next one, or from the previous one, so that one comma goes with it."""
    elements = sorted(elements, key=lambda each: (each.lineno, each.col_offset))
    position = elements.index(element)
    start = _naive_offset(text, element.lineno, element.col_offset)
    end = _naive_offset(text, element.end_lineno, element.end_col_offset)
    if position + 1 < len(elements):
        end = _naive_offset(
            text, elements[position + 1].lineno, elements[position + 1].col_offset
        )
    elif position > 0:
        start = _naive_offset(
            text,
            elements[position - 1].end_lineno,
            elements[position - 1].end_col_offset,
        )
    return start, end, ""


def naive_unroll_loop(
    workspace: Workspace, request: UnrollLoopRequest
) -> dict[str, str]:
    """Copies the body once per value with the loop variable's tokens replaced by the value, checking nothing.

    The values come from evaluating the iterable's text with the builtins; the variable is never assigned, `break`
    and `continue` are kept, and the else clause is dropped.
    """
    file = workspace.file(request.file)
    loop = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.For) and node.lineno == request.position.line
    )
    values = list(
        eval(source_segment(file.text, loop.iter), {"__builtins__": __builtins__})
    )
    lines = file.text.splitlines(keepends=True)
    body_lines = lines[loop.body[0].lineno - 1 : loop.body[-1].end_lineno]
    extra = loop.body[0].col_offset - loop.col_offset
    copies = []
    for value in values:
        for line in body_lines:
            text = line[extra:]
            tokens = []
            try:
                tokens.extend(tokenize.generate_tokens(io.StringIO(text).readline))
            except (tokenize.TokenError, SyntaxError):
                pass
            for token in reversed(tokens):
                if token.type == tokenize.NAME and token.string == loop.target.id:
                    text = text[: token.start[1]] + repr(value) + text[token.end[1] :]
            copies.append(text)
    new_lines = lines[: loop.lineno - 1] + copies + lines[loop.end_lineno :]
    return {file.path: "".join(new_lines)}


def naive_convert_to_instance_method(
    workspace: Workspace, request: ConvertToInstanceMethodRequest
) -> dict[str, str]:
    """Moves the function at the cursor to the end of the class that contains its first call, checking nothing.

    Each call `f(first, rest)` becomes `first.f(rest)`, whatever `first` is.
    """
    file = workspace.file(request.file)
    function = next(
        node
        for node in file.tree.body
        if isinstance(node, ast.FunctionDef) and node.lineno == request.position.line
    )
    lines = file.text.splitlines(keepends=True)
    calls = [
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == function.name
        and node.args
    ]
    for call in sorted(calls, key=lambda c: (c.lineno, c.col_offset), reverse=True):
        first = source_segment(file.text, call.args[0])
        rest = ", ".join(
            source_segment(file.text, argument)
            for argument in [*call.args[1:], *call.keywords]
        )
        line = lines[call.lineno - 1]
        lines[call.lineno - 1] = (
            line[: call.col_offset]
            + f"{first}.{function.name}({rest})"
            + line[call.end_col_offset :]
        )
    first_call = min(calls, key=lambda c: (c.lineno, c.col_offset))
    class_node = next(
        node
        for node in file.tree.body
        if isinstance(node, ast.ClassDef)
        and node.lineno <= first_call.lineno <= node.end_lineno
    )
    method = [
        "    " + line if line.strip() else line
        for line in lines[function.lineno - 1 : function.end_lineno]
    ]
    if class_node.end_lineno < function.lineno:
        del lines[function.lineno - 1 : function.end_lineno]
        lines[class_node.end_lineno : class_node.end_lineno] = ["\n", *method]
    else:
        lines[class_node.end_lineno : class_node.end_lineno] = ["\n", *method]
        del lines[function.lineno - 1 : function.end_lineno]
    return {file.path: "".join(lines)}


def naive_make_method_static(
    workspace: Workspace, request: MakeMethodStaticRequest
) -> dict[str, str]:
    """Adds @staticmethod and renames the receiver, then rewrites every `x.m(args)` to `Class.m(x, args)`.

    It does not look at what x is, whether the name of the class is shadowed, or who else defines m.
    """
    file = workspace.file(request.file)
    offset = file.offset_of_position(request.position)
    name = re.match(r"\w+", file.text[offset:]).group()
    class_node, method = next(
        (node, member)
        for node in ast.walk(file.tree)
        if isinstance(node, ast.ClassDef)
        for member in node.body
        if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
        and member.name == name
    )
    receiver = method.args.args[0]
    new_name = (
        request.receiver_name
        or re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", class_node.name).lower()
    )
    line_start = file.text.rfind("\n", 0, file.start_offset(method)) + 1
    indentation = file.text[line_start : file.start_offset(method)]
    edits = [(line_start, line_start, f"{indentation}@staticmethod\n")]
    for node in ast.walk(method):
        if isinstance(node, ast.Name) and node.id == receiver.arg:
            edits.append((file.start_offset(node), file.end_offset(node), new_name))
    edits.append((file.start_offset(receiver), file.end_offset(receiver), new_name))
    for node in ast.walk(file.tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == name
        ):
            receiver_text = source_segment(file.text, node.func.value)
            arguments = [*node.args, *node.keywords]
            if arguments:
                first = min(file.start_offset(argument) for argument in arguments)
                edits.append(
                    (
                        file.start_offset(node.func),
                        first,
                        f"{class_node.name}.{name}({receiver_text}, ",
                    )
                )
            else:
                edits.append(
                    (
                        file.start_offset(node.func),
                        file.end_offset(node),
                        f"{class_node.name}.{name}({receiver_text})",
                    )
                )
    text = file.text
    for start, end, replacement in sorted(set(edits), reverse=True):
        text = text[:start] + replacement + text[end:]
    return {file.path: text}


def naive_move_static_member(
    workspace: Workspace, request: MoveStaticMemberRequest
) -> dict[str, str]:
    """Moves the member's lines to the end of the target class and rewrites every `Source.name` in every file to `Target.name`, without adding imports.

    It does not look at who else uses the name, whether the classes are closed, or what the member's body means elsewhere.
    """
    file = workspace.file(request.file)
    offset = file.offset_of_position(request.position)
    name = re.match(r"\w+", file.text[offset:]).group()
    target_module, _, target_name = request.target.rpartition(".")
    target_file = (
        workspace.modules[target_module] if target_module in workspace.modules else file
    )
    target_class = next(
        node
        for node in target_file.tree.body
        if isinstance(node, ast.ClassDef) and node.name == target_name
    )
    source_class = next(
        node
        for node in file.tree.body
        if isinstance(node, ast.ClassDef)
        and node is not target_class
        and any(_naive_member_named(m, name) for m in node.body)
    )
    member = next(m for m in source_class.body if _naive_member_named(m, name))
    first = (
        file.start_offset(member.decorator_list[0])
        if getattr(member, "decorator_list", None)
        else file.start_offset(member)
    )
    start = file.text.rfind("\n", 0, first) + 1
    end = file.text.find("\n", file.end_offset(member)) + 1
    moved = file.text[start:end]
    insert_at = (
        target_file.text.find("\n", target_file.end_offset(target_class.body[-1])) + 1
    )
    edits = {file.path: [(start, end, "")]}
    edits.setdefault(target_file.path, []).append((insert_at, insert_at, moved))
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr == name
                and isinstance(node.value, ast.Name)
                and node.value.id == source_class.name
            ):
                edits.setdefault(other.path, []).append(
                    (
                        other.start_offset(node.value),
                        other.end_offset(node.value),
                        target_name,
                    )
                )
    texts = {}
    for path, file_edits in edits.items():
        text = workspace.file(path).text
        for edit_start, edit_end, replacement in sorted(set(file_edits), reverse=True):
            text = text[:edit_start] + replacement + text[edit_end:]
        texts[path] = text
    return texts


def _naive_member_named(statement: ast.stmt, name: str) -> bool:
    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return statement.name == name
    return (
        isinstance(statement, ast.Assign)
        and isinstance(statement.targets[0], ast.Name)
        and statement.targets[0].id == name
    )


def naive_extract_constant(
    workspace: Workspace, request: ExtractConstantRequest
) -> dict[str, str]:
    """Writes `NAME = <selected text>` as the first line, and the name over the selected and additional text."""
    file = workspace.file(request.file)
    selected = (
        file.offset_of_position(request.start),
        file.offset_of_position(request.end),
    )
    spans = _spans_to_replace(file, request, *selected)
    text = file.text
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + request.new_name + text[end:]
    return {
        file.path: f"{request.new_name} = {file.text[selected[0] : selected[1]]}\n"
        + text
    }


def naive_inline_function(
    workspace: Workspace, request: InlineFunctionRequest
) -> dict[str, str]:
    """Assigns the arguments to the parameters before the call's line, copies the body there, and writes the returned
    expression in place of the call, without parentheses; it checks nothing and keeps the def."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    call = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.lineno == request.position.line
        and node.func.col_offset == request.position.column - 1
    )
    name = call.func.id
    function_file, function = next(
        (other, node)
        for other in workspace.files.values()
        for node in other.tree.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )
    function_lines = function_file.text.splitlines(keepends=True)
    call_line = lines[call.lineno - 1]
    indentation = call_line[: len(call_line) - len(call_line.lstrip())]
    parameters = [a.arg for a in function.args.args]
    inserted = [
        f"{indentation}{parameter} = {source_segment(file.text, argument)}\n"
        for parameter, argument in zip(parameters, call.args)
    ]
    inserted += [
        f"{indentation}{keyword.arg} = {source_segment(file.text, keyword.value)}\n"
        for keyword in call.keywords
    ]
    *statements, returned = function.body
    for statement in statements:
        for line in function_lines[statement.lineno - 1 : statement.end_lineno]:
            inserted.append(indentation + line[function.body[0].col_offset :])
    returned_text = source_segment(function_file.text, returned.value)
    lines[call.lineno - 1] = (
        call_line[: call.col_offset] + returned_text + call_line[call.end_col_offset :]
    )
    lines[call.lineno - 1 : call.lineno - 1] = inserted
    return {file.path: "".join(lines)}


def naive_simplify_constant_condition(
    workspace: Workspace, request: SimplifyConstantConditionRequest
) -> dict[str, str]:
    """Evaluates the condition's text with the builtins and splices in the lines of the branch that runs, checking nothing.

    The branch's lines lose as many leading characters as it is indented more than the `if`, strings included; the
    `if` statement goes away with all its other lines, even when that leaves its block empty.
    When that raises, it deletes the constant operands of `and` and `or` from the condition's text.
    """
    file = workspace.file(request.file)
    statement = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.If) and node.lineno == request.position.line
    )
    condition_text = source_segment(file.text, statement.test)
    try:
        condition = eval(condition_text, {"__builtins__": __builtins__})
    except SyntaxError:  # such as a yield
        condition = False
    except NameError:
        shorter = re.sub(
            r"\b(?:True and|False or) | (?:and (?:True|False)|or (?:True|False))\b",
            "",
            condition_text,
        )
        return {file.path: file.text.replace(condition_text, shorter, 1)}
    branch = statement.body if condition else statement.orelse
    lines = file.text.splitlines(keepends=True)
    kept = []
    if branch:
        extra = branch[0].col_offset - statement.col_offset
        kept = [
            line[extra:] for line in lines[branch[0].lineno - 1 : branch[-1].end_lineno]
        ]
    new_lines = lines[: statement.lineno - 1] + kept + lines[statement.end_lineno :]
    return {file.path: "".join(new_lines)}


def naive_batch(workspace: Workspace, actions: list[BatchAction]) -> dict[str, str]:
    """Runs each action alone on the snapshot, a rename without its re-binding check, and applies the union of the edits.

    An edit that overlaps one already taken is skipped. Nothing maps locations or checks how the actions interact.
    """
    taken: list[TextEdit] = []
    for action in actions:
        request = action.request
        if isinstance(request, RenameRequest):
            try:
                edits = plan_rename(request, workspace).edits
            except RefusalError:
                continue
        elif isinstance(request, ExtractIifeRequest):
            result = extract_iife(request, workspace)
            if not isinstance(result, Success):
                continue
            edits = result.edits
        elif isinstance(request, ExtractMethodRequest):
            result = extract_method(request, workspace)
            if not isinstance(result, Success):
                continue
            edits = result.edits
        else:
            continue
        for edit in edits:
            if not any(_edits_overlap(edit, other) for other in taken):
                taken.append(edit)
    return workspace.apply_edits(taken)


def _edits_overlap(first: TextEdit, second: TextEdit) -> bool:
    return (
        first.file == second.file
        and first.start < second.end
        and second.start < first.end
    )


def naive_remove_unused_import(
    workspace: Workspace, request: RemoveUnusedImportRequest
) -> dict[str, str]:
    """Deletes the whole line at the cursor, checking nothing."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    del lines[request.position.line - 1]
    return {file.path: "".join(lines)}


def naive_introduce_guard_clause(
    workspace: Workspace, request: IntroduceGuardClauseRequest
) -> dict[str, str]:
    """Turns the `if` into `if not ...: return` and dedents its body, wherever it is."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    statement = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.If) and node.lineno == request.position.line
    )
    condition = source_segment(file.text, statement.test)
    indentation = " " * statement.col_offset
    body = [
        line.replace("    ", "", 1)
        for line in lines[statement.lineno : statement.body[-1].end_lineno]
    ]
    guard = [f"{indentation}if not {condition}:\n", f"{indentation}    return\n"]
    return {
        file.path: "".join(
            lines[: statement.lineno - 1] + guard + body + lines[statement.end_lineno :]
        )
    }


def naive_extract_generator(
    workspace: Workspace, request: ExtractGeneratorRequest
) -> dict[str, str]:
    """Wraps the selected lines in a nested generator and delegates to it, passing and returning nothing."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    selected = lines[request.start.line - 1 : request.end.line]
    indentation = selected[0][: len(selected[0]) - len(selected[0].lstrip())]
    wrapped = [
        f"{indentation}def _extracted1():\n",
        *("    " + line for line in selected),
    ]
    wrapped.append(f"{indentation}yield from _extracted1()\n")
    return {
        file.path: "".join(
            lines[: request.start.line - 1] + wrapped + lines[request.end.line :]
        )
    }


def naive_replace_duplicate_function(
    workspace: Workspace, request: ReplaceDuplicateFunctionRequest
) -> dict[str, str]:
    """Deletes the function at the cursor and replaces its name everywhere in the file, comparing nothing."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    duplicate = next(
        node
        for node in file.tree.body
        if isinstance(node, ast.FunctionDef) and node.lineno == request.position.line
    )
    del lines[duplicate.lineno - 1 : duplicate.end_lineno]
    kept_name = request.keep_name
    if kept_name is None:
        kept_line = file.text.splitlines()[request.keep.start.line - 1]
        kept_name = re.match(r"\w+", kept_line[request.keep.start.column - 1 :]).group()
    return {file.path: "".join(lines).replace(duplicate.name, kept_name)}


def naive_move_to_module(
    workspace: Workspace, request: MoveToModuleRequest
) -> dict[str, str]:
    """Appends the function to the target and imports it back where it was, checking nothing."""
    file = workspace.file(request.file)
    target_path, target_text = request.target.replace(".", "/") + ".py", ""
    if request.target in workspace.modules:
        target_path, target_text = (
            workspace.modules[request.target].path,
            workspace.modules[request.target].text,
        )
    lines = file.text.splitlines(keepends=True)
    function = next(
        node
        for node in file.tree.body
        if isinstance(node, ast.FunctionDef) and node.lineno == request.position.line
    )
    moved = "".join(lines[function.lineno - 1 : function.end_lineno])
    lines[function.lineno - 1 : function.end_lineno] = [
        f"from {request.target} import {function.name}\n"
    ]
    return {file.path: "".join(lines), target_path: target_text + "\n\n" + moved}


def naive_extract_object_from_arguments(
    workspace: Workspace, request: ExtractObjectFromArgumentsRequest
) -> dict[str, str]:
    """Groups the arguments at the position of the first grouped parameter in every call, in parameter order."""
    file = workspace.file(request.file)
    tree = syntax_trees.parse(file.text)
    function = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.lineno == request.position.line
    )
    names = [a.arg for a in function.args.args]
    first = names.index(request.parameters[0])
    count = len(request.parameters)

    class Rewrite(ast.NodeTransformer):
        def visit_Call(self, node):
            self.generic_visit(node)
            if isinstance(node.func, ast.Name) and node.func.id == function.name:
                passed = {
                    **dict(zip(names, node.args)),
                    **{k.arg: k.value for k in node.keywords},
                }
                built = ast.Call(
                    ast.Name(request.type_name, ast.Load()),
                    [passed[n] for n in request.parameters],
                    [],
                )
                rest = [passed[n] for n in names if n not in request.parameters]
                rest.insert(first, built)
                return ast.Call(node.func, rest, [])
            return node

        def visit_Name(self, node):
            if node.id in request.parameters and isinstance(node.ctx, ast.Load):
                return ast.Name(f"grouped.{node.id}", node.ctx)
            return node

    function.body = [Rewrite().visit(statement) for statement in function.body]
    tree = Rewrite().visit(tree)
    function.args.args[first : first + count] = [ast.arg("grouped", None)]
    fields = "".join(f"    {name}: object\n" for name in request.parameters)
    declaration = f"from dataclasses import dataclass\n@dataclass\nclass {request.type_name}:\n{fields}"
    return {file.path: declaration + unparse(tree)}


def naive_change_comment(
    workspace: Workspace, request: ChangeCommentRequest
) -> dict[str, str]:
    """Writes the new text over the range, whatever either is."""
    edit = TextEdit(request.file, request.start, request.end, request.new_text)
    return workspace.apply_edits([edit])


def naive_remove_comment(
    workspace: Workspace, request: RemoveCommentRequest
) -> dict[str, str]:
    """Deletes the whole lines of a range that starts with `#`, and otherwise the text of the range."""
    file = workspace.file(request.file)
    start = Position(request.start.line, 1)
    end = Position(request.end.line + 1, 1)
    first_line = file.text[file.offset_of_position(start) :]
    if not first_line.lstrip().startswith("#"):
        start, end = request.start, request.end
    return workspace.apply_edits([TextEdit(request.file, start, end, "")])


def naive_split_and_condition(
    workspace: Workspace, request: SplitAndConditionRequest
) -> dict[str, str]:
    """Splits the header line at the first ` and ` in its text and indents the rest of the statement, else and all."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    statement = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.If) and node.lineno == request.position.line
    )
    header = lines[statement.lineno - 1]
    indentation = header[: len(header) - len(header.lstrip())]
    first, rest = header.strip()[len("if ") : -len(":")].split(" and ", 1)
    headers = [f"{indentation}if {first}:\n", f"{indentation}    if {rest}:\n"]
    body = ["    " + line for line in lines[statement.lineno : statement.end_lineno]]
    return {
        file.path: "".join(
            lines[: statement.lineno - 1]
            + headers
            + body
            + lines[statement.end_lineno :]
        )
    }


def naive_join_nested_ifs(
    workspace: Workspace, request: JoinNestedIfsRequest
) -> dict[str, str]:
    """Writes `if A and B:` from the two conditions' text and dedents everything after the inner header."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    outer = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.If) and node.lineno == request.position.line
    )
    inner = outer.body[0]
    indentation = " " * outer.col_offset
    first = source_segment(file.text, outer.test)
    second = source_segment(file.text, inner.test)
    header = f"{indentation}if {first} and {second}:\n"
    body = [
        line.replace("    ", "", 1) for line in lines[inner.lineno : outer.end_lineno]
    ]
    return {
        file.path: "".join(
            lines[: outer.lineno - 1] + [header] + body + lines[outer.end_lineno :]
        )
    }


def naive_consolidate_duplicate_conditional_fragments(
    workspace: Workspace, request: ConsolidateDuplicateConditionalFragmentsRequest
) -> dict[str, str]:
    """Deletes the last statement of each branch and puts the first one, dedented by four spaces, after the `if`.

    It checks nothing: not that there is an `else`, nor that the statements are the same.
    """
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    statement = next(
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.If) and node.lineno == request.position.line
    )
    ends = _ends_of_branches(statement)
    deleted = {
        number for end in ends for number in range(end.lineno, end.end_lineno + 1)
    }
    moved = [
        line[4:] if line.startswith("    ") else line
        for line in lines[ends[0].lineno - 1 : ends[0].end_lineno]
    ]
    new_lines = []
    for number, line in enumerate(lines, 1):
        if number not in deleted:
            new_lines.append(line)
        if number == statement.end_lineno:
            new_lines.extend(moved)
    return {file.path: "".join(new_lines)}


def naive_move_statement_into_branches(
    workspace: Workspace, request: MoveStatementIntoBranchesRequest
) -> dict[str, str]:
    """Copies the statement on the cursor's line, indented by four spaces, after the last statement of each branch of
    the `if` before it, and deletes it; it checks nothing, not even that there is an `else`."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    for parent in ast.walk(file.tree):
        for block in (
            value for _, value in ast.iter_fields(parent) if isinstance(value, list)
        ):
            for previous, statement in zip(block, block[1:]):
                if (
                    isinstance(previous, ast.If)
                    and statement.lineno == request.position.line
                ):
                    moved = [
                        "    " + line
                        for line in lines[statement.lineno - 1 : statement.end_lineno]
                    ]
                    after = {end.end_lineno for end in _ends_of_branches(previous)}
                    new_lines = []
                    for number, line in enumerate(lines, 1):
                        if not statement.lineno <= number <= statement.end_lineno:
                            new_lines.append(line)
                        if number in after:
                            new_lines.extend(moved)
                    return {file.path: "".join(new_lines)}
    raise NotImplementedError("no statement after an `if` on the cursor's line")


def naive_chain_exclusive_ifs(
    workspace: Workspace, request: ChainExclusiveIfsRequest
) -> dict[str, str]:
    """Writes `elif` for the `if` of the next `if` statement in the text after the cursor's line, checking nothing.

    It does not check that the conditions are exclusive, that the bodies keep the variable, that there is no `else`,
    or that the next `if` in the text is the next statement of the same block.
    """
    file = workspace.file(request.file)
    following = sorted(
        (
            node
            for node in ast.walk(file.tree)
            if isinstance(node, ast.If) and node.lineno > request.position.line
        ),
        key=lambda node: (node.lineno, node.col_offset),
    )
    statement = following[0]
    lines = file.text.splitlines(keepends=True)
    line = lines[statement.lineno - 1]
    lines[statement.lineno - 1] = (
        line[: statement.col_offset] + "el" + line[statement.col_offset :]
    )
    return {file.path: "".join(lines)}


def _naive_reindented_to_the_end_of_the_block(
    lines: list[str], first: int, change: Callable[[str], str]
) -> None:
    """Changes the lines from `first` on, up to the first one that is indented less, without looking at strings."""
    indentation = len(lines[first]) - len(lines[first].lstrip())
    for index in range(first, len(lines)):
        line = lines[index]
        if line.strip() and len(line) - len(line.lstrip()) < indentation:
            return
        lines[index] = change(line)


def naive_collapse_else_if(
    workspace: Workspace, request: CollapseElseIfRequest
) -> dict[str, str]:
    """Joins `else:` and the `if` below it, whatever else the `else` holds, and dedents the rest."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    index = request.position.line - 1
    if not lines[index].lstrip().startswith("else"):
        index -= 1
    outer = lines[index][: len(lines[index]) - len(lines[index].lstrip())]
    if index + 1 < len(lines):
        step = len(lines[index + 1]) - len(lines[index + 1].lstrip()) - len(outer)
        _naive_reindented_to_the_end_of_the_block(
            lines, index + 1, lambda line: line[step:] if line.strip() else line
        )
        lines[index : index + 2] = [f"{outer}el{lines[index + 1].lstrip()}"]
    return {file.path: "".join(lines)}


def naive_expand_else_if(
    workspace: Workspace, request: ExpandElseIfRequest
) -> dict[str, str]:
    """Writes `else:` above the clause and indents the rest, also inside strings."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    index = request.position.line - 1
    outer = lines[index][: len(lines[index]) - len(lines[index].lstrip())]
    _naive_reindented_to_the_end_of_the_block(
        lines, index, lambda line: "    " + line if line.strip() else line
    )
    lines[index : index + 1] = [
        f"{outer}else:\n",
        lines[index].replace("elif", "if", 1),
    ]
    return {file.path: "".join(lines)}


def naive_remove_empty_conditional(
    workspace: Workspace, request: RemoveEmptyConditionalRequest
) -> dict[str, str]:
    """Deletes the cursor's line and the lines after it that are indented more or start another clause."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    first = request.position.line - 1
    outer = len(lines[first]) - len(lines[first].lstrip())
    end = first + 1
    while end < len(lines) and (
        len(lines[end]) - len(lines[end].lstrip()) > outer
        or lines[end].lstrip().startswith(("elif", "else"))
    ):
        end += 1
    lines[first:end] = [" " * outer + "pass\n"]
    return {file.path: "".join(lines)}


def naive_introduce_empty_conditional(
    workspace: Workspace, request: IntroduceEmptyConditionalRequest
) -> dict[str, str]:
    """Writes the condition before the cursor's line, whatever evaluating it does."""
    file = workspace.file(request.file)
    lines = file.text.splitlines(keepends=True)
    index = request.position.line - 1
    indentation = lines[index][: len(lines[index]) - len(lines[index].lstrip())]
    lines[index:index] = [
        f"{indentation}if {request.condition}:\n",
        f"{indentation}    pass\n",
        f"{indentation}else:\n",
        f"{indentation}    pass\n",
    ]
    return {file.path: "".join(lines)}


def naive_replace_condition_with_known_value(
    workspace: Workspace, request: ReplaceConditionWithKnownValueRequest
) -> dict[str, str]:
    """Writes `True` in the body of the nearest `if` above and `False` in its `else`, whatever it tested."""
    file = workspace.file(request.file)
    start = file.offset_of_position(request.start)
    end = file.offset_of_position(request.end)
    around = [
        node
        for node in ast.walk(file.tree)
        if isinstance(node, ast.If)
        and file.end_offset(node.test) <= start < file.end_offset(node)
    ]
    nearest = max(around, key=file.start_offset, default=None)
    is_true = nearest is None or start < file.end_offset(nearest.body[-1])
    return {file.path: file.text[:start] + str(is_true) + file.text[end:]}
