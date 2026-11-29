"""RiktigRefactor for Python: seriously safe behavior-preserving refactorings.

Each refactoring is a function in the module of the same name, such as `rename` in riktigrefactor.rename; they are not
re-exported here, because a function named like its module would hide the module.
"""

from riktigrefactor.protocol import (
    ExtractIifeRequest,
    InlineVariableRequest,
    Location,
    MoveToModuleLevelRequest,
    Position,
    Reason,
    Refused,
    RefusalError,
    RemoveDeadAssignmentRequest,
    RenameRequest,
    Result,
    Success,
    TextEdit,
)
from riktigrefactor.workspace import Workspace

__all__ = [
    "ExtractIifeRequest",
    "InlineVariableRequest",
    "Location",
    "MoveToModuleLevelRequest",
    "Position",
    "Reason",
    "Refused",
    "RefusalError",
    "RemoveDeadAssignmentRequest",
    "RenameRequest",
    "Result",
    "Success",
    "TextEdit",
    "Workspace",
]
