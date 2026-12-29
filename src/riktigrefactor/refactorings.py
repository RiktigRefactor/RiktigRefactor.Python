"""Every refactoring, in the order that `riktig-py --help` lists them.

The command line, batch mode, the tests, and RiktigRefactor.FuzzTesting read this list, so a new refactoring needs only
its module's `DESCRIPTOR` and an entry here.
"""

from __future__ import annotations

from riktigrefactor import (
    add_type_annotation,
    chain_exclusive_ifs,
    change_type_annotation,
    collapse_else_if,
    consolidate_duplicate_conditional_fragments,
    convert_to_instance_method,
    expand_else_if,
    extract_constant,
    extract_generator,
    extract_iife,
    extract_method,
    extract_object_from_arguments,
    extract_variable,
    inline_function,
    inline_variable,
    introduce_empty_conditional,
    introduce_guard_clause,
    introduce_parameter,
    join_nested_ifs,
    make_method_static,
    move_statement_into_branches,
    move_static_member,
    move_to_module,
    move_to_module_level,
    remove_dead_assignment,
    remove_empty_conditional,
    remove_unused_import,
    remove_unused_returned_value,
    rename,
    reorder_parameters,
    replace_condition_with_known_value,
    replace_duplicate_function,
    replace_parameter_with_value,
    return_from_each_branch,
    simplify_constant_condition,
    split_and_condition,
    split_variable,
    unroll_loop,
)
from riktigrefactor.refactoring_descriptor import RefactoringDescriptor

REFACTORINGS: tuple[RefactoringDescriptor, ...] = (
    rename.DESCRIPTOR,
    move_to_module_level.DESCRIPTOR,
    inline_variable.DESCRIPTOR,
    split_variable.DESCRIPTOR,
    convert_to_instance_method.DESCRIPTOR,
    remove_dead_assignment.DESCRIPTOR,
    return_from_each_branch.DESCRIPTOR,
    replace_parameter_with_value.DESCRIPTOR,
    introduce_parameter.DESCRIPTOR,
    remove_unused_returned_value.DESCRIPTOR,
    reorder_parameters.DESCRIPTOR,
    add_type_annotation.DESCRIPTOR,
    change_type_annotation.DESCRIPTOR,
    unroll_loop.DESCRIPTOR,
    simplify_constant_condition.DESCRIPTOR,
    remove_unused_import.DESCRIPTOR,
    introduce_guard_clause.DESCRIPTOR,
    split_and_condition.DESCRIPTOR,
    join_nested_ifs.DESCRIPTOR,
    consolidate_duplicate_conditional_fragments.DESCRIPTOR,
    move_statement_into_branches.DESCRIPTOR,
    chain_exclusive_ifs.DESCRIPTOR,
    collapse_else_if.DESCRIPTOR,
    expand_else_if.DESCRIPTOR,
    introduce_empty_conditional.DESCRIPTOR,
    remove_empty_conditional.DESCRIPTOR,
    replace_condition_with_known_value.DESCRIPTOR,
    replace_duplicate_function.DESCRIPTOR,
    move_to_module.DESCRIPTOR,
    extract_object_from_arguments.DESCRIPTOR,
    inline_function.DESCRIPTOR,
    extract_iife.DESCRIPTOR,
    extract_method.DESCRIPTOR,
    extract_generator.DESCRIPTOR,
    extract_constant.DESCRIPTOR,
    extract_variable.DESCRIPTOR,
    make_method_static.DESCRIPTOR,
    move_static_member.DESCRIPTOR,
)

REFACTORINGS_BY_NAME: dict[str, RefactoringDescriptor] = {
    refactoring.name: refactoring for refactoring in REFACTORINGS
}
