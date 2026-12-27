"""Every module of the running Python has been read, for what its tables in modules_without_reflection.py claim."""

import importlib.util
import warnings
from pathlib import Path

import pytest
from derived_reflection_of_modules import reflection_in

from riktigrefactor.modules_without_reflection import (
    HARMLESS_MODULES,
    HARMLESS_NAMES_OF_MODULES,
)
from riktigrefactor.reflection import HARMLESS_STANDARD_MODULES
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES

REVIEWED = {
    "aifc": ["import builtins"],
    "asyncore": [".exc_info", ".tb_frame"],
    "cgi": [".exc_info", "exec"],
    "compileall": ["import importlib.util"],
    "crypt": ["globals"],
    "dbm": ["__import__"],
    "encodings": ["__import__"],
    "msilib": ["getattr"],
    "opcode": ["import builtins"],
    "py_compile": [
        "compile",
        "import importlib._bootstrap_external",
        "import importlib.machinery",
        "import importlib.util",
    ],
    "pyclbr": ["import importlib.util"],
    "smtpd": ["__import__", "getattr", "globals", "locals"],
    "sre_compile": ["globals", "vars"],
    "sre_constants": ["globals", "vars"],
    "sre_parse": ["globals", "vars"],
    "sunau": ["import builtins"],
    "symbol": ["globals"],
    "symtable": ["globals"],
    "tkinter": [
        ".__dict__",
        ".__func__",
        ".exc_info",
        ".settrace",
        "exec",
        "getattr",
        "globals",
        "setattr",
        "vars",
    ],
    "turtle": [
        ".__code__",
        ".__dict__",
        "__import__",
        "eval",
        "exec",
        "getattr",
        "globals",
        "import inspect",
        "setattr",
    ],
    "venv": ["getattr"],
    "wsgiref": [".exc_info", "hasattr"],
    "xmlrpc": [
        ".__dict__",
        ".__mro__",
        ".exc_info",
        "dir",
        "getattr",
        "import inspect",
        "import pydoc",
    ],
}
"""What a person has read in the harmless modules, in Python 3.5 to 3.15: all of it is on objects of the module itself, on
names that it spells, or on data, as the reasons in the table of the modules say."""

MODULES_THAT_COUNT_AS_REFLECTION = {
    "annotationlib": "evaluates annotations, and gives the classes that they name",
    "antigravity": "opens a browser when it is imported",
    "bdb": "gives frames",
    "cProfile": "runs code in a string in the namespace of the program",
    "cgitb": "gives the variables of frames",
    "code": "runs code in a string",
    "codeop": "compiles code in a string",
    "copyreg": "names functions and classes for pickle",
    "ctypes": "gives an object at any address",
    "dis": "gives code objects",
    "distutils": "loads modules by their names",
    "doctest": "runs code in text",
    "ensurepip": "runs a module by its name",
    "idlelib": "runs code in text",
    "imp": "gives modules by their names",
    "lib2to3": "loads modules by their names",
    "marshal": "gives code objects",
    "modulefinder": "gives code objects",
    "parser": "compiles code",
    "pdb": "gives frames, and runs code",
    "pickletools": "is not needed by programs",
    "profile": "runs code in a string in the namespace of the program",
    "profiling": "runs code in a string in the namespace of the program",
    "pstats": "reads functions of objects that it gets, and marshal data",
    "pydoc": "finds an object by its name",
    "rlcompleter": "lists the names of objects",
    "runpy": "runs a module by its name, and gives its globals",
    "shelve": "gives what pickle saved",
    "site": "adds modules to the import path",
    "trace": "runs code in a string",
    "tracemalloc": "reads snapshots with pickle",
    "turtledemo": "loads modules by their names",
    "zipimport": "gives modules by their names",
}


def _public_modules():
    platform_directories = {"plat-aix4", "plat-darwin", "plat-linux"}
    return {
        name
        for name in STANDARD_LIBRARY_MODULES - platform_directories
        if not name.startswith("_") or name == "__future__"
    }


def test_every_public_module_is_in_a_table():
    known = {
        *HARMLESS_STANDARD_MODULES,
        *HARMLESS_NAMES_OF_MODULES,
        *MODULES_THAT_COUNT_AS_REFLECTION,
    }

    assert sorted(_public_modules() - known) == []


def test_no_module_is_in_two_tables():
    assert not HARMLESS_STANDARD_MODULES & set(HARMLESS_NAMES_OF_MODULES)
    assert not HARMLESS_STANDARD_MODULES & set(MODULES_THAT_COUNT_AS_REFLECTION)


def _sources_of(module):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        spec = importlib.util.find_spec(module)
    if spec is None or not (spec.origin or "").endswith(".py"):
        return []  # of another platform or version, or written in C
    path = Path(spec.origin)
    if not spec.submodule_search_locations:
        return [path]
    return [
        source
        for source in path.parent.rglob("*.py")
        if not any(part in ("test", "tests") for part in source.parts[-3:-1])
    ]


@pytest.mark.parametrize("module", sorted(HARMLESS_MODULES))
def test_a_harmless_module_uses_only_reflection_that_was_read(module):
    found = {
        construct
        for source in _sources_of(module)
        for construct in reflection_in(source.read_text(encoding="utf-8"))
    }

    assert sorted(found - set(REVIEWED.get(module, []))) == []
