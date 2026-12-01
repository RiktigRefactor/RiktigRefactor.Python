"""Every refactoring, in the order that `riktig-py --help` lists them.

The command line, batch mode, the tests, and RiktigRefactor.FuzzTesting read this list, so a new refactoring needs only
its module's `DESCRIPTOR` and an entry here.
"""

from riktigrefactor import (
    rename,
    move_to_module_level,
    inline_variable,
    convert_to_instance_method,
    remove_dead_assignment,
    return_from_each_branch,
    replace_parameter_with_value,
    unroll_loop,
    remove_unused_import,
    introduce_guard_clause,
    consolidate_duplicate_conditional_fragments,
    move_statement_into_branches,
    replace_duplicate_function,
    move_to_module,
    extract_object_from_arguments,
    inline_function,
    extract_iife,
    extract_generator,
    extract_constant,
    extract_variable,
)
from riktigrefactor.refactoring_descriptor import RefactoringDescriptor

REFACTORINGS: tuple[RefactoringDescriptor, ...] = (
    rename.DESCRIPTOR,
    move_to_module_level.DESCRIPTOR,
    inline_variable.DESCRIPTOR,
    convert_to_instance_method.DESCRIPTOR,
    remove_dead_assignment.DESCRIPTOR,
    return_from_each_branch.DESCRIPTOR,
    replace_parameter_with_value.DESCRIPTOR,
    unroll_loop.DESCRIPTOR,
    remove_unused_import.DESCRIPTOR,
    introduce_guard_clause.DESCRIPTOR,
    consolidate_duplicate_conditional_fragments.DESCRIPTOR,
    move_statement_into_branches.DESCRIPTOR,
    replace_duplicate_function.DESCRIPTOR,
    move_to_module.DESCRIPTOR,
    extract_object_from_arguments.DESCRIPTOR,
    inline_function.DESCRIPTOR,
    extract_iife.DESCRIPTOR,
    extract_generator.DESCRIPTOR,
    extract_constant.DESCRIPTOR,
    extract_variable.DESCRIPTOR,
)

REFACTORINGS_BY_NAME: dict[str, RefactoringDescriptor] = {refactoring.name: refactoring for refactoring in REFACTORINGS}
