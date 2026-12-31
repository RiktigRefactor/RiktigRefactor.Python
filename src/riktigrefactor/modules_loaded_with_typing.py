"""The modules that importing `typing` or `typing_extensions` loads, for Add Override Marker.

A program runs with its own directory first on the import path. With a `reprlib.py` there, it works as long as nothing
imports `reprlib`; `typing` imports `collections`, which does.
"""

from __future__ import annotations

_BY_TYPING = frozenset(
    [
        "_abc",
        "_collections",
        "_collections_abc",
        "_functools",
        "_heapq",
        "_locale",
        "_operator",
        "_sre",
        "_stat",
        "_types",
        "_typing",
        "_weakrefset",
        "_winapi",
        "abc",
        "collections",
        "contextlib",
        "copyreg",
        "enum",
        "functools",
        "genericpath",
        "heapq",
        "itertools",
        "keyword",
        "locale",
        "nt",
        "ntpath",
        "operator",
        "os",
        "posix",
        "posixpath",
        "re",
        "reprlib",
        "sre_compile",
        "sre_constants",
        "sre_parse",
        "stat",
        "types",
        "typing",
        "warnings",
        "weakref",
    ]
)
_BY_TYPING_EXTENSIONS = _BY_TYPING | frozenset(
    [
        "_ast",
        "_contextvars",
        "_opcode",
        "_opcode_metadata",
        "_py_warnings",
        "_socket",
        "_tokenize",
        "annotationlib",
        "ast",
        "contextvars",
        "dis",
        "errno",
        "importlib",
        "inspect",
        "io",
        "linecache",
        "opcode",
        "token",
        "tokenize",
        "typing_extensions",
    ]
)
MODULES_LOADED_BY = {"typing": _BY_TYPING, "typing_extensions": _BY_TYPING_EXTENSIONS}
"""By their names without submodules, in any supported version of Python, also when it starts without `site` (derived
by a test).
"""
