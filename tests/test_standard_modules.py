"""The running Python finds no module before the files of a workspace that the tool does not know of."""

import subprocess
import sys

from riktigrefactor.standard_modules import MODULES_FOUND_BEFORE_ANY_FILE

_PRINT_MODULES = """
import site
import sys
import _imp
frozen = _imp._frozen_module_names() if hasattr(_imp, "_frozen_module_names") else []
found = {*sys.builtin_module_names, *sys.modules, *frozen}
print(" ".join(sorted({name.partition(".")[0] for name in found} - {"__main__"})))
"""


def test_modules_that_are_found_before_any_file_are_known() -> None:
    # -S keeps the .pth files of installed packages, which can import anything, from running.
    output = subprocess.run(
        [sys.executable, "-I", "-S", "-c", _PRINT_MODULES],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert set(output.split()) - MODULES_FOUND_BEFORE_ANY_FILE == set()
