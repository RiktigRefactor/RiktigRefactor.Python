# ruff: noqa
"""Answers questions about the Python that runs it, for a riktig-py that another Python runs.

It reads a line of JSON with a list of questions, each `[module, function, arguments]`, and writes one with a list of
answers. It must run on every Python that a project can have, and never imports or runs code of the workspace.
"""

import json
import os
import sys
import threading

from riktigrefactor import (
    compiler_of_the_running_python,
    library_of_the_running_python,
    module_attributes,
    names_of_the_running_python,
)
from riktigrefactor.compiler_of_the_running_python import (
    CompiledCode,
    CompiledScope,
    DoesNotCompileError,
    DoesNotParseError,
)
from riktigrefactor.standard_object import StandardObject

STACK_SIZE = 128 * 1024 * 1024
RECURSION_LIMIT = 100000
"""Both as for the command line."""

_RECORDS = {
    record.__name__: record for record in (StandardObject, CompiledScope, CompiledCode)
}
_MODULES = {
    module.__name__.rpartition(".")[2]: module
    for module in (
        compiler_of_the_running_python,
        library_of_the_running_python,
        module_attributes,
        names_of_the_running_python,
    )
}


def as_json(value):
    # type: (object) -> object
    """What is not the same in JSON becomes a list that starts with a word."""
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if type(value).__name__ in _RECORDS:
        return [type(value).__name__] + [as_json(item) for item in value]
    if isinstance(value, (tuple, list, frozenset, set)):
        kind = "frozenset" if isinstance(value, (frozenset, set)) else "tuple"
        items = sorted(value) if kind == "frozenset" else value
        return [kind] + [as_json(item) for item in items]
    if isinstance(value, dict):
        return ["dict"] + [[key, as_json(item)] for key, item in value.items()]
    if isinstance(value, bytes):
        return ["bytes", value.decode("latin-1")]
    if isinstance(value, complex):
        return ["complex", value.real, value.imag]
    if value is Ellipsis:
        return ["ellipsis"]
    raise TypeError("cannot send " + repr(value))


def from_json(value):
    # type: (object) -> object
    if not isinstance(value, list):
        return value
    kind, items = value[0], value[1:]
    if kind == "dict":
        return {key: from_json(item) for key, item in items}
    if kind == "bytes":
        return items[0].encode("latin-1")
    if kind == "complex":
        return complex(*items)
    if kind == "ellipsis":
        return Ellipsis
    values = [from_json(item) for item in items]
    if kind in _RECORDS:
        return _RECORDS[kind](*values)
    return frozenset(values) if kind == "frozenset" else tuple(values)


def _answer(question):
    # type: (list) -> list
    module, function, arguments = question
    try:
        found = getattr(_MODULES[module], function)
        return ["is", as_json(found(*from_json(arguments)))]
    except DoesNotCompileError as error:
        kind = "parse" if isinstance(error, DoesNotParseError) else "compile"
        return ["does not " + kind, str(error), error.lineno, error.offset]
    except (TypeError, RecursionError) as error:
        return [type(error).__name__, str(error)]
    except Exception as error:
        return ["failed", type(error).__name__ + ": " + str(error)]


def _serve(questions, answers):
    # type: (object, object) -> None
    names = names_of_the_running_python
    about = {
        "version": sys.version_info[:2],
        "modules": sorted(names.STANDARD_LIBRARY_MODULES),
        "keywords": sorted(names.KEYWORDS),
        "soft_keywords": sorted(names.SOFT_KEYWORDS),
    }
    answers.write(json.dumps(about) + "\n")
    answers.flush()
    for line in questions:
        answers.write(json.dumps([_answer(q) for q in json.loads(line)]) + "\n")
        answers.flush()


def main():
    # type: () -> None
    """Whatever a module of the standard library prints or reads must not mix with the questions and answers."""
    questions = os.fdopen(os.dup(0), "r", encoding="ascii", newline="\n")
    answers = os.fdopen(os.dup(1), "w", encoding="ascii", newline="\n")
    null = os.open(os.devnull, os.O_RDWR)
    for descriptor in (0, 1, 2):
        os.dup2(null, descriptor)
    threading.stack_size(STACK_SIZE)
    sys.setrecursionlimit(RECURSION_LIMIT)
    thread = threading.Thread(target=_serve, args=(questions, answers))
    thread.start()
    thread.join()
