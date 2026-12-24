import pytest

from riktigrefactor.cli import build_argument_parser
from riktigrefactor.protocol import (
    ALL_DYNAMIC_ACCESSES,
    DynamicAccess,
    Position,
    Refused,
    RenameRequest,
    Success,
    allowed_dynamic_accesses_from_options,
)
from riktigrefactor.rename import rename
from riktigrefactor.workspace import Workspace

_INSTANCE_ATTRIBUTE_PROGRAM = "class C:\n    def __init__(self):\n        self.x = 1\n"

_PROGRAMS_NEEDING_ONE_ACCESS = {
    "locals": (
        DynamicAccess.LOCALS,
        "def f():\n    x = 1\n    return locals()\n",
        Position(2, 5),
    ),
    "vars-without-arguments": (
        DynamicAccess.LOCALS,
        "def f():\n    x = 1\n    return vars()\n",
        Position(2, 5),
    ),
    "globals": (DynamicAccess.GLOBALS, "x = 1\nprint(globals())\n", Position(1, 1)),
    "dunder-globals": (
        DynamicAccess.GLOBALS,
        "x = 1\ndef f():\n    pass\nprint(f.__globals__)\n",
        Position(1, 1),
    ),
    "eval": (DynamicAccess.EVAL, "x = 1\neval(str(1))\n", Position(1, 1)),
    "frames": (
        DynamicAccess.FRAMES,
        "import sys\nx = 1\nprint(sys._getframe().f_locals)\n",
        Position(2, 1),
    ),
    "getattr": (
        DynamicAccess.GETATTR,
        "x = 1\ngetattr(object, 'x', 0)\n",
        Position(1, 1),
    ),
    "star-import": (
        DynamicAccess.STAR_IMPORT,
        "x = 1\nfrom main import *  # y\n",
        Position(1, 1),
    ),
    "kwargs": (
        DynamicAccess.KWARGS,
        "def f(x=0):\n    return x\nf(**{})\n",
        Position(1, 7),
    ),
    "main-import": (
        DynamicAccess.MAIN_IMPORT,
        "x = 1\nimport __main__\n",
        Position(1, 1),
    ),
    "attribute-namespace-dict": (
        DynamicAccess.NAMESPACE_DICT,
        _INSTANCE_ATTRIBUTE_PROGRAM + "C().__dict__\n",
        Position(3, 14),
    ),
    "attribute-vars-of-object": (
        DynamicAccess.NAMESPACE_DICT,
        _INSTANCE_ATTRIBUTE_PROGRAM + "vars(C())\n",
        Position(3, 14),
    ),
    "attribute-matching-string": (
        DynamicAccess.MATCHING_STRINGS,
        _INSTANCE_ATTRIBUTE_PROGRAM + "print('x')\n",
        Position(3, 14),
    ),
    "attribute-getattr": (
        DynamicAccess.GETATTR,
        _INSTANCE_ATTRIBUTE_PROGRAM + "getattr(C(), 'x')\n",
        Position(3, 14),
    ),
}


@pytest.mark.parametrize("case", _PROGRAMS_NEEDING_ONE_ACCESS)
def test_only_the_matching_option_allows_the_rename(case, tmp_path):
    needed_access, program, cursor = _PROGRAMS_NEEDING_ONE_ACCESS[case]
    (tmp_path / "main.py").write_text(program, encoding="utf-8")
    workspace = Workspace.load(tmp_path)

    every_other_access = ALL_DYNAMIC_ACCESSES - {needed_access}
    refused = rename(
        RenameRequest("main.py", cursor, "y", every_other_access), workspace
    )
    allowed = rename(
        RenameRequest("main.py", cursor, "y", frozenset({needed_access})), workspace
    )

    assert isinstance(refused, Refused), refused
    assert needed_access.value in refused.reasons[0].suggestion
    assert isinstance(allowed, Success), allowed
    assert "dynamic-access" in {warning.code for warning in allowed.warnings}


def test_allow_dynamic_access_is_every_option():
    assert (
        allowed_dynamic_accesses_from_options({"allowDynamicAccess": True})
        == ALL_DYNAMIC_ACCESSES
    )


def test_command_line_has_a_flag_for_each_option():
    arguments = build_argument_parser().parse_args(
        [
            "rename",
            "--new-name",
            "y",
            "--allow-eval-access",
            "--allow-star-import-access",
        ]
    )

    assert arguments.allowed_dynamic_accesses == [
        DynamicAccess.EVAL,
        DynamicAccess.STAR_IMPORT,
    ]
