# Library

```python
from riktigrefactor import ExtractIifeRequest, Position, RenameRequest, Workspace
from riktigrefactor.extract_iife import extract_iife
from riktigrefactor.rename import rename

workspace = Workspace.load("path/to/project")
renamed = rename(RenameRequest("src/order.py", Position(12, 5), "count"), workspace)
extracted = extract_iife(
    ExtractIifeRequest("src/order.py", Position(12, 19), Position(12, 30)), workspace
)
```

`ExtractGeneratorRequest(file, start, end)` goes with `riktigrefactor.extract_generator.extract_generator`.
`ReplaceDuplicateFunctionRequest(file, position, keep=location)` goes with `riktigrefactor.replace_duplicate_function.replace_duplicate_function`.
`MoveToModuleRequest(file, position, target, allow_import_changes=False, create_target=False)` goes with `riktigrefactor.move_to_module.move_to_module`.
`ExtractObjectFromArgumentsRequest(file, position, parameters, type_name, parameter_name)` goes with `riktigrefactor.extract_object_from_arguments.extract_object_from_arguments`.
`ReorderParametersRequest(file, position, parameters, allow_evaluation_order_changes=False)` goes with `riktigrefactor.reorder_parameters.reorder_parameters`.
`ExtractMethodRequest(file, start, end, new_name)` goes with `riktigrefactor.extract_method.extract_method`.
`ExtractIifeRequest` also takes `new_name` with `all_occurrences=True`.
`ExtractVariableRequest(file, start, end, new_name)` goes with `riktigrefactor.extract_variable.extract_variable`.
The other refactorings take a cursor: `MoveToModuleLevelRequest`, `RemoveDeadAssignmentRequest`, `InlineVariableRequest`, `ReturnFromEachBranchRequest`, `ReplaceParameterWithValueRequest`, `UnrollLoopRequest`, `RemoveUnusedImportRequest`, `IntroduceGuardClauseRequest`, `SplitAndConditionRequest`, `JoinNestedIfsRequest`, `CollapseElseIfRequest`, `ExpandElseIfRequest`, `ConsolidateDuplicateConditionalFragmentsRequest`, `MoveStatementIntoBranchesRequest`, and `SimplifyConstantConditionRequest`, each with the function of the matching module, such as `riktigrefactor.inline_variable.inline_variable`.
`ChainExclusiveIfsRequest` takes a cursor and `allow_custom_equality`, for `riktigrefactor.chain_exclusive_ifs.chain_exclusive_ifs`.
`IntroduceEmptyConditionalRequest` takes a cursor, the `condition`, `allow_custom_equality`, and `allow_unproven_boolean`, for `riktigrefactor.introduce_empty_conditional.introduce_empty_conditional`.
`IntroduceParameterRequest` takes a range, `new_name` and `use_default_value`, for `riktigrefactor.introduce_parameter.introduce_parameter`.
`AddOverrideMarkerRequest` takes a cursor, for `riktigrefactor.add_override_marker.add_override_marker`.
`AddTypeAnnotationRequest` takes a cursor, `type`, or `types`, a tuple of pairs of a name and a type, `type_imports`, a tuple of import statements, and `allow_annotation_readers`, for `riktigrefactor.add_type_annotation.add_type_annotation`.
`ChangeTypeAnnotationRequest` takes the same, for `riktigrefactor.change_type_annotation.change_type_annotation`.
`RemoveUnusedReturnedValueRequest` takes a cursor and `allow_earlier_release`, for `riktigrefactor.remove_unused_returned_value.remove_unused_returned_value`.
`RemoveEmptyConditionalRequest` takes a cursor, `allow_custom_equality`, `allow_unproven_boolean`, and `allow_fewer_evaluations`, for `riktigrefactor.remove_empty_conditional.remove_empty_conditional`.
`ReplaceConditionWithKnownValueRequest` takes a range, `allow_custom_equality`, and `allow_unproven_boolean`, for `riktigrefactor.replace_condition_with_known_value.replace_condition_with_known_value`.
`ConvertToInstanceMethodRequest` takes a cursor, the `receiver`, and `allow_open_class`.
`MakeMethodStaticRequest` takes a cursor and `receiver_name` (optional), for `riktigrefactor.make_method_static.make_method_static`.
`MoveStaticMemberRequest` takes a cursor, `target` (a class name, or `module.Class`), `allow_import_changes`, `create_target`, and `allow_open_class`, for `riktigrefactor.move_static_member.move_static_member`.
`ExtractConstantRequest` takes a range, the `new_name`, and `additional_occurrences`, a tuple of `Location`s, or of `LocationToFind(file, selection_pattern)`s, or `all_occurrences=True`; so does `ExtractVariableRequest`.
`SplitVariableRequest(file, position, new_name)` goes with `riktigrefactor.split_variable.split_variable`.
`ChangeCommentRequest(file, start, end, new_text)` goes with `riktigrefactor.change_comment.change_comment`, and `RemoveCommentRequest(file, start, end)` with `riktigrefactor.remove_comment.remove_comment`.
`InlineFunctionRequest` takes a cursor, and `inline_all` and `new_local_names`, for `riktigrefactor.inline_function.inline_function`.

The request of an [experimental refactoring](command-line.md#experimental-refactorings) also takes `experimental`; without `experimental=True`, its function refuses with `experimental-refactoring`.

The library checks a change against the Python that runs it, whatever the project says: run it with the version that the project targets.
Only the command line and the MCP server [choose a version](command-line.md#the-python-version) and start it.

Every request also takes `selection_pattern`, which makes the refactoring refuse a location that holds [something else](command-line.md#checking-the-location).
`riktigrefactor.selection_pattern.locate_by_pattern(file, selection_pattern, is_range, workspace)` finds a location from the pattern alone ([locating by pattern](command-line.md#locating-by-pattern)), or raises `RefusalError`.

Install the package with `pip install riktigrefactor`.
The result follows the [protocol](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/request-and-result-protocol.md): a `Success` with edits (1-based lines and columns), or a `Refused` with reason codes; `riktigrefactor.protocol.to_json` gives the JSON form.
The workspace is not modified; `Workspace.apply_edits(edits)` returns the new text of each changed file.
