"""Introduce Empty Conditional: puts `if condition: pass` / `else: pass` before a statement.

See docs/introduce-empty-conditional.md.
"""

from __future__ import annotations

import argparse
import ast
import copy
import warnings
from dataclasses import replace

from riktigrefactor import syntax_trees
from riktigrefactor.conditions_on_locals import (
    ConditionsOnLocals,
    add_options_that_assume_plain_values,
    local_test,
    not_supported,
    tests_in,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.if_chains import block_containing, is_elif
from riktigrefactor.protocol import (
    ALLOW_UNPROVEN_BOOLEAN_OPTION,
    IntroduceEmptyConditionalRequest,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    allow_custom_equality_from_options,
    condition_from_options,
    experimental_refactoring,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.reindentation import indentation_of
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.source_statements import (
    continues_the_line_before,
    newline_of,
    parent_map,
    statement_start,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


class IntroduceEmptyConditionalCodes:
    """The refusal codes of Introduce Empty Conditional (see refusal-codes.md)."""

    INVALID_CONDITION = "invalid-condition"
    STATEMENT_NOT_SUPPORTED = "statement-not-supported"
    DOCSTRING_WOULD_CHANGE = "docstring-would-change"


@experimental_refactoring
def introduce_empty_conditional(
    request: IntroduceEmptyConditionalRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    parents = parent_map(file.tree)
    text, condition = _parsed_condition(request.condition)
    statement = _statement_at(file, parents, file.offset_of_position(request.position))
    edit = _edit(
        workspace, file, statement, _function_around(file, parents, statement), text
    )
    new_workspace = verify_edits(workspace, (edit,), edited_regions_are_rewritten=True)
    new_file = new_workspace.file(file.path)
    _check_tree(file, new_file, statement, condition)
    try:
        assumptions = _prove_evaluation_has_no_effect(
            new_workspace, new_file, edit.start.line, request
        )
    except RefusalError as refusal:
        # Its location is in the edited file, which the caller never sees.
        raise RefusalError(
            refusal.code,
            refusal.message,
            file.location_of_node(statement),
            refusal.suggestion,
        ) from None
    return Success(
        workspace.root_text,
        (edit,),
        tuple(
            replace(warning, location=file.location_of_node(statement))
            for warning in assumptions
        ),
    )


def _parsed_condition(text: str) -> tuple[str, ast.expr]:
    text = text.strip()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = syntax_trees.parse(f"if {text}:\n    pass\n")
    except (SyntaxError, ValueError):
        tree = None
    is_one_line_condition = (
        tree is not None
        and len(tree.body) == 1
        and isinstance(tree.body[0], ast.If)
        and tree.body[0].body[0].lineno == 2
        and len(tree.body[0].body) == 1
        and not tree.body[0].orelse
        and isinstance(tree.body[0].body[0], ast.Pass)
    )
    if not is_one_line_condition or "\n" in text or "\r" in text:
        raise RefusalError(
            IntroduceEmptyConditionalCodes.INVALID_CONDITION,
            f"{text!r} is not one Python expression on one line, without a comment.",
        )
    condition = tree.body[0].test
    if any(local_test(test) is None for test in tests_in(condition)):
        raise not_supported(None)
    return text, condition


def _statement_at(
    file: SourceFile, parents: dict[int, ast.AST], offset: int
) -> ast.stmt:
    found = None
    for node in ast.walk(file.tree):
        if (
            isinstance(node, ast.stmt)
            and statement_start(file, node) <= offset < file.end_offset(node)
            and (
                found is None
                or statement_start(file, node) >= statement_start(file, found)
            )
        ):
            found = node
    if found is None:
        raise RefusalError(
            IntroduceEmptyConditionalCodes.STATEMENT_NOT_SUPPORTED,
            "The cursor is not on a statement.",
        )
    if is_elif(file, found, parents.get(id(found))):
        raise _statement_refusal(
            file,
            found,
            "The cursor is on an elif clause, before which no statement can go.",
        )
    line_start = file.line_start_offset(
        file.position_of_offset(statement_start(file, found)).line
    )
    if indentation_of(file, found).strip(" \t") or continues_the_line_before(
        file, line_start
    ):
        raise _statement_refusal(
            file,
            found,
            "The statement does not start its line, so the if has no place.",
        )
    return found


def _statement_refusal(
    file: SourceFile, statement: ast.stmt, message: str
) -> RefusalError:
    return RefusalError(
        IntroduceEmptyConditionalCodes.STATEMENT_NOT_SUPPORTED,
        message,
        file.location_of_node(statement),
    )


def _function_around(
    file: SourceFile, parents: dict[int, ast.AST], statement: ast.stmt
) -> ast.FunctionDef | ast.AsyncFunctionDef:
    node = parents[id(statement)]
    while not isinstance(node, (*_FUNCTIONS, ast.ClassDef, ast.Module)):
        node = parents[id(node)]
    if not isinstance(node, _FUNCTIONS):
        raise _statement_refusal(
            file,
            statement,
            "The statement is at module level or in a class body, where other code can change what a condition tests.",
        )
    if node.body[0] is statement and ast.get_docstring(node, clean=False) is not None:
        raise RefusalError(
            IntroduceEmptyConditionalCodes.DOCSTRING_WOULD_CHANGE,
            "The statement is the docstring of its function, which would lose it. Put the cursor on a later statement.",
            file.location_of_node(statement),
        )
    return node


def _edit(
    workspace: Workspace,
    file: SourceFile,
    statement: ast.stmt,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    condition: str,
) -> TextEdit:
    outer = indentation_of(file, statement)
    function_indentation = file.text[
        file.line_start_offset(function.lineno) : file.start_offset(function)
    ]
    body_indentation = indentation_of(file, function.body[0])
    inner = outer + (body_indentation[len(function_indentation) :] or "    ")
    newline = newline_of(file.text)
    lines = [f"{outer}if {condition}:", f"{inner}pass", f"{outer}else:", f"{inner}pass"]
    offset = statement_start(file, statement) - len(outer)
    return workspace.edit(
        file.path, offset, offset, "".join(line + newline for line in lines)
    )


def _check_tree(
    old: SourceFile, new: SourceFile, statement: ast.stmt, condition: ast.expr
) -> None:
    """The new tree is the old one with only the empty conditional before the statement."""
    expected = copy.deepcopy(old.tree)
    statement_index = next(
        index for index, node in enumerate(ast.walk(old.tree)) if node is statement
    )
    counterpart = list(ast.walk(expected))[statement_index]
    block = block_containing(parent_map(expected)[id(counterpart)], counterpart)
    position = next(i for i, item in enumerate(block) if item is counterpart)
    block.insert(position, ast.If(condition, [ast.Pass()], [ast.Pass()]))
    if syntax_trees.dump(expected) != syntax_trees.dump(new.tree):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The new code is not the original with an empty conditional before the statement.",
        )


def _prove_evaluation_has_no_effect(
    new_workspace: Workspace,
    new_file: SourceFile,
    line: int,
    request: IntroduceEmptyConditionalRequest,
) -> list[RefactoringWarning]:
    context = AnalyzedWorkspace(new_workspace, analyze_workspace(new_workspace))
    conditions = ConditionsOnLocals(
        context, new_file, request.allow_custom_equality, request.allow_unproven_boolean
    )
    new_if = next(
        node
        for node in ast.walk(new_file.tree)
        if isinstance(node, ast.If) and node.lineno == line
    )
    for node in tests_in(new_if.test):
        test = local_test(node)
        assert test is not None
        conditions.check_has_no_effect(test)
        conditions.check_is_bound(test)
    return conditions.warnings


def _add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--condition",
        required=True,
        help="the condition, such as 'kind == \"night\"', which tests only local variables",
    )
    add_options_that_assume_plain_values(command)


DESCRIPTOR = RefactoringDescriptor(
    name="introduce-empty-conditional",
    help="put `if CONDITION: pass` / `else: pass` before a statement",
    location_kind=AtCursor(),
    request_class=IntroduceEmptyConditionalRequest,
    run=introduce_empty_conditional,
    request_from_options=lambda location, options: IntroduceEmptyConditionalRequest(
        location.file,
        location.start,
        condition_from_options(options),
        allow_custom_equality_from_options(options),
        location.selection_pattern,
        allow_unproven_boolean=true_or_false_option(
            options, ALLOW_UNPROVEN_BOOLEAN_OPTION
        ),
    ),
    add_command_line_options=_add_options,
    request_from_command_line=lambda location, arguments: (
        IntroduceEmptyConditionalRequest(
            location.file,
            location.start,
            arguments.condition,
            arguments.allow_custom_equality,
            location.selection_pattern,
            allow_unproven_boolean=arguments.allow_unproven_boolean,
        )
    ),
)
