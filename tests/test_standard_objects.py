"""`Target` describes the standard library in plain data; code that decides by it must decide as with the live objects."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from riktigrefactor.standard_object import builtin_class
from riktigrefactor.target_python import RUNNING_PYTHON


def test_the_descriptions_say_what_the_live_objects_say() -> None:
    script = Path(__file__).with_name("derived_standard_objects.py")
    source = str(Path(__file__).parents[1] / "src")

    result = subprocess.run(
        [sys.executable, str(script)],
        env={**os.environ, "PYTHONPATH": source},
        stdout=subprocess.PIPE,
        check=True,
        text=True,
    )

    found = json.loads(result.stdout.splitlines()[-1])
    assert found["differences"] == []
    assert found["compared"] > 10_000


def test_one_object_with_several_names_has_one_description() -> None:
    def described(module: str, name: str) -> object:
        return RUNNING_PYTHON.standard_object(module, name)

    assert described("os", "path") == described("shutil", "os.path")
    assert described("typing", "Text") == builtin_class("str")
    assert described("io", "BytesIO") == described("_io", "BytesIO")
    assert described("builtins", "IOError") == described("builtins", "OSError")
    assert described("types", "LambdaType") == described("types", "FunctionType")
    assert described("typing", "Mapping") != described("collections.abc", "Mapping")
