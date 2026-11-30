"""RiktigRefactor for Python: seriously safe behavior-preserving refactorings.

Each refactoring is a function in the module of the same name, such as `rename` in riktigrefactor.rename; they are not
re-exported here, because a function named like its module would hide the module.
"""

from riktigrefactor.protocol import (
    ALL_DYNAMIC_ACCESSES,
    ConvertToInstanceMethodRequest,
    DynamicAccess,
    ExtractConstantRequest,
    ExtractGeneratorRequest,
    ExtractIifeRequest,
    ExtractVariableRequest,
    InlineFunctionRequest,
    InlineVariableRequest,
    Location,
    MoveToModuleLevelRequest,
    Position,
    Reason,
    Refused,
    RefusalError,
    RemoveDeadAssignmentRequest,
    RemoveUnusedImportRequest,
    IntroduceGuardClauseRequest,
    RenameRequest,
    ReplaceParameterWithValueRequest,
    Result,
    ReturnFromEachBranchRequest,
    Success,
    TextEdit,
    UnrollLoopRequest,
)
from riktigrefactor.workspace import Workspace

__all__ = [
    "ALL_DYNAMIC_ACCESSES",
    "ConvertToInstanceMethodRequest",
    "DynamicAccess",
    "ExtractConstantRequest",
    "ExtractGeneratorRequest",
    "ExtractIifeRequest",
    "ExtractVariableRequest",
    "InlineFunctionRequest",
    "InlineVariableRequest",
    "Location",
    "MoveToModuleLevelRequest",
    "Position",
    "Reason",
    "Refused",
    "RefusalError",
    "RemoveDeadAssignmentRequest",
    "RemoveUnusedImportRequest",
    "IntroduceGuardClauseRequest",
    "RenameRequest",
    "ReplaceParameterWithValueRequest",
    "Result",
    "ReturnFromEachBranchRequest",
    "Success",
    "TextEdit",
    "UnrollLoopRequest",
    "Workspace",
]
