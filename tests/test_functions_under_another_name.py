"""A refactoring that is refused for a function is refused however the program names that function."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest
from program_runner import run_program
from test_cases import (
    REFACTORINGS,
    run_input_program,
    strip_markers_from_files,
    write_tree,
)

from riktigrefactor.protocol import Refused
from riktigrefactor.workspace import Workspace

FORMS = (
    "plain",
    "from import",
    "import as",
    "module import as",
    "assigned function",
    "assigned module",
    "through a workspace module",
    "module through a workspace module",
    "conditional import",
)


def _name_the_function(form, module, function):
    """The statements that import it, the expression that then means it, and the other files."""
    if module == "builtins" and form == "plain":
        return "", function, {}
    if form == "plain":
        return "import " + module, module + "." + function, {}
    if form == "from import":
        return f"from {module} import {function}", function, {}
    if form == "import as":
        return f"from {module} import {function} as other", "other", {}
    if form == "module import as":
        return f"import {module} as other", "other." + function, {}
    if form == "assigned function":
        if module == "builtins":
            return "other = " + function, "other", {}
        return f"import {module}\nother = {module}.{function}", "other", {}
    if form == "assigned module":
        return f"import {module}\nother = {module}", "other." + function, {}
    if form == "through a workspace module":
        library = f"from {module} import {function} as other\n"
        return "from lib import other", "other", {"lib.py": library}
    if form == "module through a workspace module":
        library = f"import {module}\n"
        expression = f"lib.{module}.{function}"
        return "import lib", expression, {"lib.py": library}
    assert form == "conditional import", form
    statements = "try:\n    import {0}\nexcept ImportError:\n    {0} = None"
    return statements.format(module), module + "." + function, {}


def _rename_in_the_files_that_the_root_names(workspace, request):
    """What a rename does that does not see that the program changes `sys.path`."""
    changed = REFACTORINGS["rename"].naive(workspace, request)
    return {
        path: text for path, text in changed.items() if not path.startswith("other/")
    }


def _rename_but_not_on_modules_found_by_name(workspace, request):
    """What a rename does that takes what `import_module("prices")` or `sys.modules["prices"]` gives for another object."""
    changed = REFACTORINGS["rename"].naive(workspace, request)
    for end in ")]":
        changed["main.py"] = changed["main.py"].replace(
            end + ".amount()", end + ".total()"
        )
    return changed


class Program:
    def __init__(
        self,
        refactoring,
        files,
        options=None,
        entry="main.py",
        since=(3, 5),
        before=None,
        naive=None,
    ) -> None:
        self.refactoring = refactoring
        self.files = {path: dedent(text) for path, text in files.items()}
        self.options = options or {}
        self.entry = entry
        self.since = since
        self.before = before
        self.naive = naive or REFACTORINGS[refactoring].naive

    def skip_unless_python_fits(self):
        if sys.version_info < self.since:
            pytest.skip("the program needs Python {}.{}".format(*self.since))
        if self.before and sys.version_info >= self.before:
            pytest.skip("Python {}.{} no longer runs the program".format(*self.before))


class Scenario(Program):
    """A program with `IMPORT_IT` and `FUNCTION` where it imports and uses `module.function`."""

    def __init__(self, module, function, code, refactoring, files, **details) -> None:
        super().__init__(refactoring, files, **details)
        self.module = module
        self.function = function
        self.code = code

    def written_with(self, form):
        statements, expression, others = _name_the_function(
            form, self.module, self.function
        )
        files = {
            path: text.replace("IMPORT_IT", statements).replace("FUNCTION", expression)
            for path, text in self.files.items()
        }
        next_to_the_script = Path(self.entry).parent
        others = {
            (next_to_the_script / path).as_posix(): text
            for path, text in others.items()
        }
        assert not set(others) & set(files)
        return Program(
            self.refactoring,
            dict(files, **others),
            self.options,
            self.entry,
            self.since,
            self.before,
            self.naive,
        )


AMOUNT = {"newName": "amount"}
PRICES = """\
    def total():  # |total
        return 1
    """
PRICES_ON_ANOTHER_PATH = {
    "prices.py": PRICES,
    "other/prices.py": """\
        def total():
            return 2
        """,
}

SCENARIOS = {
    "rename a function that vars lists": Scenario(
        "builtins",
        "vars",
        "dynamic-access-possible",
        "rename",
        {
            "prices.py": PRICES,
            "main.py": """\
                import prices
                IMPORT_IT
                print(prices.total(), dict(FUNCTION(prices))["to" + "tal"]())
                """,
        },
        options=AMOUNT,
    ),
    "rename a function that getmembers lists": Scenario(
        "inspect",
        "getmembers",
        "dynamic-access-possible",
        "rename",
        {
            "prices.py": PRICES,
            "main.py": """\
                import prices
                IMPORT_IT
                print(prices.total(), [n for n, v in FUNCTION(prices) if n[0] != "_"])
                """,
        },
        options=AMOUNT,
    ),
    "rename a function found in globals": Scenario(
        "builtins",
        "globals",
        "dynamic-access-possible",
        "rename",
        {
            "main.py": """\
                IMPORT_IT
                def total():  # |total
                    return 1

                print(total(), FUNCTION()["to" + "tal"]())
                """
        },
        options=AMOUNT,
    ),
    "rename a local that locals lists": Scenario(
        "builtins",
        "locals",
        "dynamic-access-possible",
        "rename",
        {
            "main.py": """\
                IMPORT_IT
                def show():
                    total = 1  # |total
                    return total, sorted(FUNCTION())

                print(show())
                """
        },
        options=AMOUNT,
    ),
    "rename a function of a module that is imported by its name": Scenario(
        "importlib",
        "import_module",
        "dynamic-access-possible",
        "rename",
        {
            "prices.py": PRICES,
            "main.py": """\
                import prices
                IMPORT_IT
                print(prices.total(), FUNCTION("prices").total())
                """,
        },
        options=AMOUNT,
        naive=_rename_but_not_on_modules_found_by_name,
    ),
    "rename a function that a static method finds in a module": Scenario(
        "builtins",
        "staticmethod",
        "dynamic-access-possible",
        "rename",
        {
            "prices.py": PRICES,
            "main.py": """\
                import importlib
                import prices
                IMPORT_IT
                class Tools:
                    @FUNCTION
                    def names(module):
                        return dict(module.__dict__)
                print(prices.total(), Tools.names(importlib.import_module("prices"))["to" + "tal"]())
                """,
        },
        options=AMOUNT,
    ),
    "rename where sys.path changes": Scenario(
        "sys",
        "path",
        "module-may-have-another-name",
        "rename",
        dict(
            PRICES_ON_ANOTHER_PATH,
            **{
                "main.py": """\
                    IMPORT_IT
                    FUNCTION.insert(0, "other")
                    import prices
                    print(prices.total())
                    """
            },
        ),
        options=AMOUNT,
        naive=_rename_in_the_files_that_the_root_names,
    ),
    "rename where a site directory is added": Scenario(
        "site",
        "addsitedir",
        "module-may-have-another-name",
        "rename",
        dict(
            PRICES_ON_ANOTHER_PATH,
            **{
                "app/main.py": """\
                    IMPORT_IT
                    FUNCTION("other")
                    import prices
                    print(prices.total())
                    """
            },
        ),
        options=AMOUNT,
        entry="app/main.py",
        naive=_rename_in_the_files_that_the_root_names,
    ),
    "rename a variable that getclosurevars names": Scenario(
        "inspect",
        "getclosurevars",
        "dynamic-access-possible",
        "rename",
        {
            "main.py": """\
                IMPORT_IT
                def values(f):
                    return sorted(FUNCTION(f).nonlocals)
                def outer():
                    total = 1  # |total
                    def inner():
                        return total
                    return inner
                print(values(outer()))
                """
        },
        options=AMOUNT,
    ),
    "rename a function that timeit calls in a string": Scenario(
        "timeit",
        "timeit",
        "dynamic-access-possible",
        "rename",
        {
            "prices.py": PRICES,
            "main.py": """\
                IMPORT_IT
                import prices
                FUNCTION("p.total()", "import prices as p", number=1)
                print(prices.total())
                """,
        },
        options=AMOUNT,
    ),
    "rename a test that unittest finds by its name": Scenario(
        "unittest",
        "main",
        "attribute-not-supported",
        "rename",
        {
            "main.py": """\
                import io
                import unittest
                IMPORT_IT
                class OrderTest(unittest.TestCase):
                    def check_total(self):  # |check_total
                        print("ran")

                FUNCTION(
                    argv=["x", "OrderTest.check_" + "total"],
                    exit=False,
                    testRunner=unittest.TextTestRunner(stream=io.StringIO()),
                )
                """
        },
        options={"newName": "check_amount"},
    ),
    "rename an attribute that a log format names": Scenario(
        "logging",
        "Formatter",
        "dynamic-access-possible",
        "rename",
        {
            "main.py": """\
                import logging
                import sys
                IMPORT_IT
                class Order:
                    def __init__(self):
                        self.total = 1  # |total
                    def show(self):
                        return self.total
                options = {"style": "{", "fmt": "{order.to" + "tal}"}
                handler = logging.StreamHandler(sys.stdout)
                handler.setFormatter(FUNCTION(**options))
                log = logging.getLogger("a")
                log.addHandler(handler)
                order = Order()
                log.warning("x", extra={"order": order})
                print(order.show())
                """
        },
        options=AMOUNT,
    ),
    "rename a method that pytest gives to a plugin as a fixture": Scenario(
        "pytest",
        "fixture",
        "attribute-not-supported",
        "rename",
        {
            "orders.py": """\
                class Order:
                    def total(self):  # |total
                        return 1
                """,
            "test_order.py": """\
                from _pytest.compat import safe_getattr
                from orders import Order
                IMPORT_IT

                @FUNCTION
                def order():
                    return Order()

                def test_total(order):
                    assert safe_getattr(order, "to" + "tal", None)
                """,
            "main.py": """\
                import subprocess, sys
                pytest_of_the_order = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_order.py"],
                    stdout=subprocess.PIPE,
                    universal_newlines=True,
                )
                print(pytest_of_the_order.stdout.splitlines()[-1].split(" in ")[0])
                """,
        },
        options=AMOUNT,
    ),
    "rename an attribute that getattr finds": Scenario(
        "builtins",
        "getattr",
        "dynamic-access-possible",
        "rename",
        {
            "main.py": """\
                IMPORT_IT
                class Order:
                    def __init__(self):
                        self.total = 1  # |total
                    def show(self):
                        return self.total
                order = Order()
                print(order.show(), FUNCTION(order, "to" + "tal"))
                """
        },
        options=dict(AMOUNT, allowOpenClass=True),
    ),
    "rename a function that exec calls": Scenario(
        "builtins",
        "exec",
        "dynamic-access-possible",
        "rename",
        {
            "prices.py": PRICES,
            "main.py": """\
                import prices
                IMPORT_IT
                FUNCTION("print(prices.to" + "tal())")
                print(prices.total())
                """,
        },
        options=AMOUNT,
    ),
    "rename a function of a module in sys.modules": Scenario(
        "sys",
        "modules",
        "dynamic-access-possible",
        "rename",
        {
            "prices.py": PRICES,
            "main.py": """\
                import prices
                IMPORT_IT
                print(prices.total(), FUNCTION["prices"].total())
                """,
        },
        options=AMOUNT,
        naive=_rename_but_not_on_modules_found_by_name,
    ),
    "rename a function of the module that getmodule gives": Scenario(
        "inspect",
        "getmodule",
        "dynamic-access-possible",
        "rename",
        {
            "prices.py": PRICES,
            "main.py": """\
                import prices
                IMPORT_IT
                print(prices.total(), FUNCTION(prices.total).total())
                """,
        },
        options=AMOUNT,
        naive=_rename_but_not_on_modules_found_by_name,
    ),
    "rename a function of a module that patch replaces": Scenario(
        "unittest.mock",
        "patch",
        "dynamic-access-possible",
        "rename",
        {
            "pkg/__init__.py": "",
            "pkg/prices.py": PRICES,
            "fake.py": """\
                import types
                names = {"to" + "tal": lambda: 2}
                prices = types.SimpleNamespace(**names)
                """,
            "main.py": """\
                import fake
                import pkg.prices
                IMPORT_IT
                with FUNCTION("pkg.prices", fake.prices):
                    print(pkg.prices.total())
                """,
        },
        options=AMOUNT,
    ),
    "reorder parameters of a function called through getattr": Scenario(
        "builtins",
        "getattr",
        "calls-not-traced",
        "reorder-parameters",
        {
            "prices.py": """\
                def total(a, b):  # |total
                    return a - b
                """,
            "main.py": """\
                import prices
                IMPORT_IT
                print(prices.total(5, 3), FUNCTION(prices, "to" + "tal")(5, 3))
                """,
        },
        options={"parameters": ["b", "a"]},
    ),
    "inline a function that setattr replaces": Scenario(
        "builtins",
        "setattr",
        "function-not-inlinable",
        "inline-function",
        {
            "prices.py": """\
                def total(a):
                    return a

                def show():
                    return total(5)  # [total(5)]
                """,
            "main.py": """\
                import prices
                IMPORT_IT
                FUNCTION(prices, "to" + "tal", lambda a: 7)
                print(prices.show())
                """,
        },
    ),
    "inline a function that calls sys._getframe": Scenario(
        "sys",
        "_getframe",
        "body-not-inlinable",
        "inline-function",
        {
            "main.py": """\
                IMPORT_IT
                def where():
                    return str(FUNCTION())[-6:]
                def show():
                    return where()  # [where()]
                print(show())
                """
        },
        since=(3, 7),
    ),
    "inline a function that calls traceback.extract_stack": Scenario(
        "traceback",
        "extract_stack",
        "body-not-inlinable",
        "inline-function",
        {
            "main.py": """\
                IMPORT_IT
                def where():
                    return FUNCTION()[-1].name
                def show():
                    return where()  # [where()]
                print(show())
                """
        },
    ),
    "inline a function that patch replaces under a computed name": Scenario(
        "unittest.mock",
        "patch",
        "function-not-inlinable",
        "inline-function",
        {
            "prices.py": """\
                def total(a):
                    return a

                def show():
                    return total(5)  # [total(5)]
                """,
            "main.py": """\
                import prices
                IMPORT_IT
                with FUNCTION.multiple("prices", **{"to" + "tal": lambda a: 7}):
                    print(prices.show())
                """,
        },
    ),
    "move a function that calls sys._getframe": Scenario(
        "sys",
        "_getframe",
        "body-depends-on-its-module",
        "move-to-module",
        {
            "prices.py": "",
            "main.py": """\
                IMPORT_IT
                import prices
                def where():  # |where
                    return FUNCTION().f_code.co_filename.endswith("main.py")
                print(where())
                """,
        },
        options={"target": "prices"},
    ),
    "introduce a parameter for a logging call": Scenario(
        "logging",
        "warning",
        "expression-not-extractable",
        "introduce-parameter",
        {
            "main.py": """\
                import logging
                import sys
                IMPORT_IT
                logging.basicConfig(format="%(funcName)s", stream=sys.stdout)
                def where():
                    return FUNCTION("x")  # [FUNCTION("x")]
                def show():
                    return where()
                print(show())
                """
        },
        options={"newName": "logged"},
    ),
    "annotate a method that dataclass reads": Scenario(
        "dataclasses",
        "dataclass",
        "annotations-may-be-read",
        "add-type-annotation",
        {
            "main.py": """\
                IMPORT_IT

                @FUNCTION
                class Order:
                    def __init__(self, value):  # |value
                        self.value = value

                print(Order.__doc__)
                """
        },
        options={"type": "int"},
        since=(3, 7),
    ),
    "annotate a function that singledispatch registers": Scenario(
        "functools",
        "singledispatch",
        "annotations-may-be-read",
        "add-type-annotation",
        {
            "main.py": """\
                IMPORT_IT

                def on_int(value):  # |value
                    return "int"

                @FUNCTION
                def kind(value):
                    return "other"

                try:
                    kind.register(on_int)
                except TypeError:
                    pass
                print(kind(1))
                """
        },
        options={"type": "int"},
        since=(3, 7),
    ),
    "annotate a method that singledispatchmethod registers": Scenario(
        "functools",
        "singledispatchmethod",
        "annotations-may-be-read",
        "add-type-annotation",
        {
            "main.py": """\
                IMPORT_IT

                class Shop:
                    @FUNCTION
                    def kind(self, value):
                        return "other"

                    def on_int(self, value):  # |value
                        return "int"

                try:
                    Shop.__dict__["kind"].register(Shop.on_int)
                except TypeError:
                    pass
                print(Shop().kind(1))
                """
        },
        options={"type": "int"},
        since=(3, 8),
    ),
    "annotate a function that inspect.signature reads": Scenario(
        "inspect",
        "signature",
        "annotations-may-be-read",
        "add-type-annotation",
        {
            "main.py": """\
                IMPORT_IT

                def price(value):  # |value
                    return value

                print(FUNCTION(price))
                """
        },
        options={"type": "int"},
    ),
    "annotate a function that help shows": Scenario(
        "builtins",
        "help",
        "annotations-may-be-read",
        "add-type-annotation",
        {
            "main.py": """\
                IMPORT_IT

                def price(value):  # |value
                    return value

                FUNCTION(price)
                """
        },
        options={"type": "int"},
    ),
}


def _check_refusal(program, code, directory):
    program.skip_unless_python_fits()
    write_tree(directory, program.files)
    files, selection_file, selection = strip_markers_from_files(program.files)
    _run(program, files, directory)
    refactoring = REFACTORINGS[program.refactoring]
    write_tree(directory, files)
    request = refactoring.make_request(selection_file, selection, program.options)

    result = refactoring.run(request, Workspace.load(directory))

    assert isinstance(result, Refused), "accepted, expected the refusal " + code
    assert result.reasons[0].code == code, result.reasons


def _run(program, files, directory):
    """What the program prints and how it ends; it must end well."""
    if program.entry == "main.py":
        outcome = run_input_program(directory, files)
        return outcome.standard_output, outcome.exit_code
    write_tree(directory, files)
    completed = _run_entry(program.entry, directory)
    assert completed.returncode == 0, completed.stderr
    return completed.stdout, completed.returncode


def _run_entry(entry, directory):
    """`run_program` runs only `main.py`, and here the script's directory must not be the root."""
    environment = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("PYTHON")
    }
    return subprocess.run(
        [sys.executable, "-s", "-B", entry],
        cwd=str(directory),
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _check_that_the_naive_change_is_seen(program, directory):
    program.skip_unless_python_fits()
    files, selection_file, selection = strip_markers_from_files(program.files)
    before = _run(program, files, directory / "before")
    refactoring = REFACTORINGS[program.refactoring]
    workspace = Workspace.load(directory / "before")
    request = refactoring.make_request(selection_file, selection, program.options)

    changed = dict(files, **program.naive(workspace, request))

    write_tree(directory / "after", changed)
    if program.entry == "main.py":
        outcome = run_program(directory / "after")
        after = outcome.standard_output, outcome.exit_code
    else:
        completed = _run_entry(program.entry, directory / "after")
        after = completed.stdout, completed.returncode
    assert after != before


MATRIX = [(name, form) for name in SCENARIOS for form in FORMS]


@pytest.mark.parametrize("scenario, form", MATRIX)
def test_refused_however_the_function_is_named(scenario, form, tmp_path):
    program = SCENARIOS[scenario].written_with(form)

    _check_refusal(program, SCENARIOS[scenario].code, tmp_path)


@pytest.mark.parametrize("scenario, form", MATRIX)
def test_every_form_does_what_the_plain_form_does(scenario, form, tmp_path):
    def output(of_form):
        program = SCENARIOS[scenario].written_with(of_form)
        files, _, _ = strip_markers_from_files(program.files)
        return _run(program, files, tmp_path / of_form)

    SCENARIOS[scenario].skip_unless_python_fits()

    if form != "plain":
        assert output(form) == output("plain")


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_the_naive_change_is_seen(scenario, tmp_path):
    program = SCENARIOS[scenario].written_with("plain")

    _check_that_the_naive_change_is_seen(program, tmp_path)


# Programs that name a function in other ways, each with the code that a refusal of it should have.
OTHER_PROGRAMS = {
    "inspect as an attribute of dataclasses": (
        "annotations-may-be-read",
        Program(
            "add-type-annotation",
            {
                "main.py": """\
                    import dataclasses
                    def f(x):  # |x
                        return x
                    print(dataclasses.inspect.signature(f))
                    """
            },
            {"type": "int"},
            since=(3, 7),
            before=(3, 15),
        ),
    ),
    "a subclass of a variable that holds the class becomes a dataclass": (
        "annotations-may-be-read",
        Program(
            "add-type-annotation",
            {
                "main.py": """\
                    import dataclasses

                    class Order:
                        def __init__(self, value):  # |value
                            self.value = value

                    Base = Order
                    @dataclasses.dataclass(init=False)
                    class Big(Base):
                        pass

                    print(Big.__doc__)
                    """
            },
            {"type": "int"},
            since=(3, 7),
        ),
    ),
    "a decorator of the program is called getter": (
        "annotations-may-be-read",
        Program(
            "add-type-annotation",
            {
                "main.py": """\
                    class Registry:
                        def getter(self, function):
                            print(function.__annotations__)
                            return function

                    registry = Registry()

                    @registry.getter
                    def price(value):  # |value
                        return value
                    """
            },
            {"type": "int"},
        ),
    ),
    "a decorator that is an attribute of its module, on a function whose signature is read": (
        "annotations-may-be-read",
        Program(
            "add-type-annotation",
            {
                "main.py": """\
                    import contextlib
                    import inspect

                    @contextlib.contextmanager
                    def price(value):  # |value
                        yield value

                    print(inspect.signature(price))
                    """
            },
            {"type": "int"},
        ),
    ),
    "a moved function calls globals under another name, which the target also imports": (
        "body-depends-on-its-module",
        Program(
            "move-to-module",
            {
                "other.py": "from builtins import globals as g\n",
                "main.py": """\
                    from builtins import globals as g
                    import other

                    def first():  # |first
                        return "mark" in g()

                    mark = 1
                    print(first())
                    """,
            },
            {"target": "other"},
        ),
    ),
    "dir of a package that is not in the workspace, in an inlined function": (
        "body-not-inlinable",
        Program(
            "inline-function",
            {
                "main.py": """\
                    try:
                        from past.builtins import dir
                    except ImportError:
                        from builtins import dir

                    def where():
                        return sorted(dir())

                    def show():
                        x = 1
                        return where(), x  # |where

                    print(show())
                    """
            },
            {},
        ),
    ),
    "builtins.help": (
        "annotations-may-be-read",
        Program(
            "add-type-annotation",
            {
                "main.py": """\
                    import builtins

                    def price(value):  # |value
                        return value

                    builtins.help(price)
                    """
            },
            {"type": "int"},
        ),
    ),
    "inspect imported from a workspace module under another name": (
        "annotations-may-be-read",
        Program(
            "add-type-annotation",
            {
                "lib.py": "import inspect\n",
                "main.py": """\
                    from lib import inspect as i

                    def price(value):  # |value
                        return value

                    print(i.signature(price))
                    """,
            },
            {"type": "int"},
        ),
    ),
    "singledispatch imported under another name from a workspace module": (
        "annotations-may-be-read",
        Program(
            "add-type-annotation",
            {
                "lib.py": "from functools import singledispatch\n",
                "main.py": """\
                    from lib import singledispatch as by_type

                    def on_int(value):  # |value
                        return "int"

                    @by_type
                    def kind(value):
                        return "other"

                    try:
                        kind.register(on_int)
                    except TypeError:
                        pass
                    print(kind(1))
                    """,
            },
            {"type": "int"},
            since=(3, 7),
        ),
    ),
    "getattr under another name, for Replace Parameter with Value": (
        "calls-not-traced",
        Program(
            "replace-parameter-with-value",
            {
                "prices.py": """\
                    def total(a, b):  # |b
                        return a - b
                    """,
                "main.py": """\
                    import prices
                    from builtins import getattr as g
                    print(prices.total(5, 3), g(prices, "to" + "tal")(5, 4))
                    """,
            },
        ),
    ),
    "setattr under another name replaces a function that gets a keyword": (
        "parameter-keyword-use-possible",
        Program(
            "rename",
            {
                "prices.py": """\
                    def total(a):  # |a
                        return a

                    def show():
                        return total(a=5)
                    """,
                "main.py": """\
                    import prices
                    from builtins import setattr as other
                    other(prices, "to" + "tal", lambda **given: given["a"])
                    print(prices.show())
                    """,
            },
            AMOUNT,
        ),
    ),
    "getattr under another name, for Extract Object from Arguments": (
        "dynamic-access-possible",
        Program(
            "extract-object-from-arguments",
            {
                "prices.py": """\
                    def total(a: int, b: int):  # |total
                        return a - b
                    """,
                "main.py": """\
                    import prices
                    from builtins import getattr as g
                    print(prices.total(5, 3), g(prices, "to" + "tal")(5, 4))
                    """,
            },
            {"parameters": ["a", "b"], "typeName": "Pair", "parameterName": "pair"},
            since=(3, 7),
        ),
    ),
    "vars under another name replaces an inlined function": (
        "function-not-inlinable",
        Program(
            "inline-function",
            {
                "prices.py": """\
                    def total(a):
                        return a

                    def show():
                        return total(5)  # [total(5)]
                    """,
                "main.py": """\
                    import prices
                    from builtins import vars as other
                    other(prices)["to" + "tal"] = lambda a: 7
                    print(prices.show())
                    """,
            },
        ),
    ),
    "locals through builtins under another name, in an inlined function": (
        "body-not-inlinable",
        Program(
            "inline-function",
            {
                "main.py": """\
                    import builtins as other
                    def where():
                        return sorted(other.locals())
                    def show():
                        x = 1
                        return where(), x  # [where()]
                    print(show())
                    """
            },
        ),
    ),
    "a frame from sys._getframe in a variable, for Introduce Parameter": (
        "expression-not-extractable",
        Program(
            "introduce-parameter",
            {
                "main.py": """\
                    import sys
                    other = sys._getframe
                    def where():
                        return str(other())[-9:]  # [other()]
                    def show():
                        return where()
                    print(show())
                    """
            },
            {"newName": "frame"},
            since=(3, 7),
        ),
    ),
    "a frame from sys._getframe in a dict, in an inlined function": (
        "body-not-inlinable",
        Program(
            "inline-function",
            {
                "main.py": """\
                    import sys
                    others = {"frame": sys._getframe}
                    def where():
                        return str(others["frame"]())[-6:]
                    def show():
                        return where()  # [where()]
                    print(show())
                    """
            },
            since=(3, 7),
        ),
    ),
    "a frame from an attribute that holds sys._getframe, in an inlined function": (
        "body-not-inlinable",
        Program(
            "inline-function",
            {
                "main.py": """\
                    import sys
                    import types
                    others = types.SimpleNamespace(frame=sys._getframe)
                    def where():
                        return str(others.frame())[-6:]
                    def show():
                        return where()  # [where()]
                    print(show())
                    """
            },
            since=(3, 7),
        ),
    ),
    "a frame from a variable of another module, in an inlined function": (
        "body-not-inlinable",
        Program(
            "inline-function",
            {
                "lib.py": "import sys\nother = sys._getframe\n",
                "main.py": """\
                    from lib import other
                    def where():
                        return str(other())[-6:]
                    def show():
                        return where()  # [where()]
                    print(show())
                    """,
            },
            since=(3, 7),
        ),
    ),
    "a moved function logs under another name, which the target also imports": (
        "body-depends-on-its-module",
        Program(
            "move-to-module",
            {
                "other.py": "from logging import warning as report\n",
                "main.py": """\
                    import other
                    import logging
                    import sys
                    from logging import warning as report
                    logging.basicConfig(format="%(module)s", stream=sys.stdout)
                    def first():  # |first
                        report("x")
                    first()
                    """,
            },
            {"target": "other"},
        ),
    ),
    "the program's own sorted changes sys.path": (
        "module-may-have-another-name",
        Program(
            "rename",
            dict(
                PRICES_ON_ANOTHER_PATH,
                **{
                    "main.py": """\
                        import sys
                        def sorted(paths):
                            paths.insert(0, "other")
                        sorted(sys.path)
                        import prices
                        print(prices.total())
                        """
                },
            ),
            AMOUNT,
            naive=_rename_in_the_files_that_the_root_names,
        ),
    ),
    "the program's own object has __getattr__": (
        "attribute-not-supported",
        Program(
            "rename",
            {
                "main.py": """\
                    class object:
                        def __getattr__(self, name):
                            return name

                    class Order(object):
                        def __init__(self, known):
                            if known:
                                self.total = 1  # |total
                        def get(self):
                            return self.total

                    print(Order(True).get(), Order(False).get())
                    """
            },
            AMOUNT,
        ),
    ),
    "setattr under another name changes a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    from builtins import setattr as other
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        other(item, "name", "b")
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "vars under another name changes a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    from builtins import vars as other
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        other(item)["name"] = "b"
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "setattr in a variable changes a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    other = setattr
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        other(item, "name", "b")
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "locals through a workspace module, for Extract Variable": (
        "dynamic-access-possible",
        Program(
            "extract-variable",
            {
                "lib.py": "import builtins\n",
                "main.py": """\
                    import lib
                    def show():
                        y = 1 + 2  # [1 + 2]
                        return y, sorted(lib.builtins.locals())
                    print(show())
                    """,
            },
            {"newName": "zz"},
        ),
    ),
    "locals through a workspace module, for Extract IIFE": (
        "dynamic-scope-access",
        Program(
            "extract-iife",
            {
                "lib.py": "import builtins\n",
                "main.py": """\
                    import lib
                    def show():
                        # [
                        y = 1 + 2
                        z = y * 2
                        # ]
                        return y, z, sorted(lib.builtins.locals())
                    print(show())
                    """,
            },
        ),
    ),
    "setattr under another name replaces a lock": (
        "returns-not-supported",
        Program(
            "remove-unused-returned-value",
            {
                "main.py": """\
                    import threading
                    from builtins import setattr as s
                    class Swallow:
                        def __enter__(self):
                            return self
                        def __exit__(self, *args):
                            return True

                    class Owner:
                        def __init__(self):
                            self._lock = threading.Lock()
                            s(self, "_lo" + "ck", Swallow())

                        def get(self, text):
                            def f():
                                with self._lock:
                                    int(text)
                                    unread = 1
                                    return unread, 2

                            unread, b = f()  # |unread
                            return b

                    try:
                        print(Owner().get("a"))
                    except Exception as e:
                        print(type(e).__name__)
                    """
            },
        ),
    ),
    "a subclass of a variable that holds the class replaces its lock": (
        "returns-not-supported",
        Program(
            "remove-unused-returned-value",
            {
                "main.py": """\
                    import threading

                    class Swallow:
                        def __enter__(self):
                            return self
                        def __exit__(self, *args):
                            return True

                    class Owner:
                        def __init__(self):
                            self._lock = threading.Lock()

                        def get(self, text):
                            def f():
                                with self._lock:
                                    int(text)
                                    unread = 1
                                    return unread, 2

                            unread, b = f()  # |unread
                            return b
                    Base = Owner
                    class Child(Base):
                        def __init__(self):
                            for name in ["_lo" + "ck"]:
                                self.__dict__[name] = Swallow()

                    try:
                        print(Child().get("a"))
                    except Exception as e:
                        print(type(e).__name__)
                    """
            },
        ),
    ),
    "sys._getframe in a variable that map calls, in an inlined function": (
        "body-not-inlinable",
        Program(
            "inline-function",
            {
                "main.py": """\
                    import sys
                    other = sys._getframe
                    def where():
                        return str(list(map(other, [0])))[-7:]
                    def show():
                        return where()  # [where()]
                    print(show())
                    """
            },
            since=(3, 7),
        ),
    ),
    "sys._getframe in a variable that is a keyword argument, in an inlined function": (
        "body-not-inlinable",
        Program(
            "inline-function",
            {
                "main.py": """\
                    import sys
                    from itertools import groupby
                    other = sys._getframe
                    def where():
                        return str([next(groupby([0], key=other))[0]])[-7:]
                    def show():
                        return where()  # [where()]
                    print(show())
                    """
            },
            since=(3, 7),
        ),
    ),
    "sys._getframe in a dict, which map calls, in an inlined function": (
        "body-not-inlinable",
        Program(
            "inline-function",
            {
                "main.py": """\
                    import sys
                    others = {"frame": sys._getframe}
                    def where():
                        return str(list(map(others["frame"], [0])))[-7:]
                    def show():
                        return where()  # [where()]
                    print(show())
                    """
            },
            since=(3, 7),
        ),
    ),
    "sys._getframe that a function returns to map, in an inlined function": (
        "body-not-inlinable",
        Program(
            "inline-function",
            {
                "main.py": """\
                    import sys
                    def other():
                        return sys._getframe
                    def where():
                        return str(list(map(other(), [0])))[-7:]
                    def show():
                        return where()  # [where()]
                    print(show())
                    """
            },
            since=(3, 7),
        ),
    ),
    "a method of a logger in a variable, for Introduce Parameter": (
        "expression-not-extractable",
        Program(
            "introduce-parameter",
            {
                "main.py": """\
                    import logging
                    import sys
                    logging.basicConfig(format="%(funcName)s", stream=sys.stdout)
                    log = logging.getLogger("a").warning
                    def first():
                        return log("x")  # [log("x")]
                    def show():
                        return first()
                    show()
                    """
            },
            {"newName": "logged"},
        ),
    ),
    "a method of a logger in a variable that map calls, for Introduce Parameter": (
        "expression-not-extractable",
        Program(
            "introduce-parameter",
            {
                "main.py": """\
                    import logging
                    import sys
                    logging.basicConfig(format="%(funcName)s", stream=sys.stdout)
                    log = logging.getLogger("a").warning
                    def first():
                        return list(map(log, ["x"]))  # [list(map(log, ["x"]))]
                    def show():
                        return first()
                    show()
                    """
            },
            {"newName": "logged"},
        ),
    ),
    "a method of a logger in a variable, in a moved function": (
        "body-depends-on-its-module",
        Program(
            "move-to-module",
            {
                "other.py": "from logs import log\n",
                "logs.py": "import logging\nlog = logging.getLogger('a').warning\n",
                "main.py": """\
                    import other
                    import logging
                    import sys
                    from logs import log
                    logging.basicConfig(format="%(module)s", stream=sys.stdout)
                    def first():  # |first
                        log("x")
                    first()
                    """,
            },
            {"target": "other"},
        ),
    ),
    "map calls setattr, which changes a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        list(map(setattr, [item], ["name"], ["b"]))
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "map calls setattr in a variable, which changes a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    other = setattr
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        list(map(other, [item], ["name"], ["b"]))
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "partial binds setattr to the object of a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    from functools import partial
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        partial(setattr, item)("name", "b")
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "a variable holds setattr bound to the object of a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    from functools import partial
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        put = partial(setattr, item)
                        put("name", "b")
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "object.__setattr__ in a variable changes a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    other = object.__setattr__
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        other(item, "name", "b")
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "__setattr__ of the object, in a variable, changes a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        put = item.__setattr__
                        put("name", "b")
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "map calls __setattr__ of the object of a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        list(map(item.__setattr__, ["name"], ["b"]))
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "map calls vars, which changes a repeated attribute": (
        "dynamic-access-possible",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        next(map(vars, [item]))["name"] = "b"
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "map calls setattr in a variable, which replaces a lock": (
        "returns-not-supported",
        Program(
            "remove-unused-returned-value",
            {
                "main.py": """\
                    import threading
                    other = setattr
                    class Swallow:
                        def __enter__(self):
                            return self
                        def __exit__(self, *args):
                            return True

                    class Owner:
                        def __init__(self):
                            self._lock = threading.Lock()
                            list(map(other, [self], ["_lo" + "ck"], [Swallow()]))

                        def get(self, text):
                            def f():
                                with self._lock:
                                    int(text)
                                    unread = 1
                                    return unread, 2

                            unread, b = f()  # |unread
                            return b

                    try:
                        print(Owner().get("a"))
                    except Exception as e:
                        print(type(e).__name__)
                    """
            },
        ),
    ),
    "object.__setattr__ in a variable replaces a lock": (
        "returns-not-supported",
        Program(
            "remove-unused-returned-value",
            {
                "main.py": """\
                    import threading
                    other = object.__setattr__
                    class Swallow:
                        def __enter__(self):
                            return self
                        def __exit__(self, *args):
                            return True

                    class Owner:
                        def __init__(self):
                            self._lock = threading.Lock()
                            other(self, "_lo" + "ck", Swallow())

                        def get(self, text):
                            def f():
                                with self._lock:
                                    int(text)
                                    unread = 1
                                    return unread, 2

                            unread, b = f()  # |unread
                            return b

                    try:
                        print(Owner().get("a"))
                    except Exception as e:
                        print(type(e).__name__)
                    """
            },
        ),
    ),
    "a partial of setattr in a variable replaces a lock": (
        "returns-not-supported",
        Program(
            "remove-unused-returned-value",
            {
                "main.py": """\
                    import threading
                    from functools import partial
                    other = partial(setattr)
                    class Swallow:
                        def __enter__(self):
                            return self
                        def __exit__(self, *args):
                            return True

                    class Owner:
                        def __init__(self):
                            self._lock = threading.Lock()
                            other(self, "_lo" + "ck", Swallow())

                        def get(self, text):
                            def f():
                                with self._lock:
                                    int(text)
                                    unread = 1
                                    return unread, 2

                            unread, b = f()  # |unread
                            return b

                    try:
                        print(Owner().get("a"))
                    except Exception as e:
                        print(type(e).__name__)
                    """
            },
        ),
    ),
    "map calls a method of a logger, for Introduce Parameter": (
        "expression-not-extractable",
        Program(
            "introduce-parameter",
            {
                "main.py": """\
                    import logging
                    import sys
                    logging.basicConfig(format="%(funcName)s", stream=sys.stdout)
                    log = logging.getLogger("a")
                    def first():
                        return list(map(log.warning, ["x"]))  # [list(map(log.warning, ["x"]))]
                    def show():
                        return first()
                    show()
                    """
            },
            {"newName": "logged"},
        ),
    ),
    "partial of a method of a logger in a variable, for Introduce Parameter": (
        "expression-not-extractable",
        Program(
            "introduce-parameter",
            {
                "main.py": """\
                    import logging
                    import sys
                    logging.basicConfig(format="%(funcName)s", stream=sys.stdout)
                    from functools import partial
                    log = partial(logging.getLogger("a").warning, "x")
                    def first():
                        return log()  # [log()]
                    def show():
                        return first()
                    show()
                    """
            },
            {"newName": "logged"},
        ),
    ),
    "a method calls setattr of its superclass, which changes a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    class Item:
                        def __init__(self):
                            self.name = "a"
                    def show(item):
                        first = item.name  # [item.name]
                        item.__class__.__setattr__(item, "name", "b")
                        return first, item.name
                    print(show(Item()))
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "__setattr__ of super changes a repeated attribute": (
        "expression-not-stable",
        Program(
            "extract-variable",
            {
                "main.py": """\
                    class Item:
                        def __init__(self):
                            self.name = "a"
                        def show(self):
                            first = self.name  # [self.name]
                            super().__setattr__("name", "b")
                            return first, self.name
                    print(Item().show())
                    """
            },
            {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
        ),
    ),
    "the file of a traceback, in a moved function": (
        "body-depends-on-its-module",
        Program(
            "move-to-module",
            {
                "other.py": "",
                "main.py": """\
                    import other
                    def first():  # |first
                        try:
                            int("x")
                        except ValueError as error:
                            name = error.__traceback__.tb_frame.f_code.co_filename
                            return name.endswith("main.py")
                    print(first())
                    """,
            },
            {"target": "other"},
        ),
    ),
}


@pytest.mark.parametrize("name", OTHER_PROGRAMS)
def test_refused_although_the_function_is_hard_to_recognize(name, tmp_path):
    code, program = OTHER_PROGRAMS[name]

    _check_refusal(program, code, tmp_path)


@pytest.mark.parametrize("name", OTHER_PROGRAMS)
def test_the_naive_change_of_another_program_is_seen(name, tmp_path):
    _, program = OTHER_PROGRAMS[name]

    _check_that_the_naive_change_is_seen(program, tmp_path)


HARMLESS = {
    "os.path.join under another name": Program(
        "rename",
        {
            "main.py": """\
                from os.path import join as other
                def total():  # |total
                    return other("a", "b")
                print(total())
                """
        },
        AMOUNT,
    ),
    "str in a variable": Program(
        "rename",
        {
            "main.py": """\
                s = str
                def total():  # |total
                    return s(1)
                print(total())
                """
        },
        AMOUNT,
    ),
    "the program's own function in a variable": Program(
        "rename",
        {
            "main.py": """\
                def total():  # |total
                    return 1
                other = total
                print(other())
                """
        },
        AMOUNT,
    ),
    "max from builtins under another name, in an inlined function": Program(
        "inline-function",
        {
            "main.py": """\
                from builtins import max as largest
                def biggest():
                    return largest(1, 2)
                def show():
                    return biggest()  # [biggest()]
                print(show())
                """
        },
    ),
    "a function in a variable, in an inlined function, where another file logs": Program(
        "inline-function",
        {
            "log.py": """\
                import logging
                import sys
                def report():
                    logging.warning(sys._getframe().f_lineno)
                """,
            "main.py": """\
                import log
                largest = max
                def biggest():
                    return largest(1, 2)
                def show():
                    return biggest()  # [biggest()]
                print(show())
                """,
        },
    ),
    "a method, in an inlined function, where a variable holds sys._getframe": Program(
        "inline-function",
        {
            "main.py": """\
                import sys
                frame = sys._getframe
                def words(text):
                    return text.split()
                def show():
                    return words("a b")  # [words("a b")]
                print(show(), frame().f_lineno)
                """
        },
    ),
    "a parameter, in an inlined function, where only calls use a variable with sys._getframe": Program(
        "inline-function",
        {
            "main.py": """\
                import sys
                frame = sys._getframe
                def first(largest):
                    return largest(1, 2)
                def show():
                    return first(max)  # [first(max)]
                print(show(), frame().f_lineno)
                """
        },
    ),
    "a parameter, in an inlined function, where a string names a function": Program(
        "inline-function",
        {
            "main.py": """\
                def first(largest):
                    return largest(1, 2)
                def show():
                    return first(max)  # [first(max)]
                print(show(), len("sys._getframe"))
                """
        },
    ),
    "a lock of a class that is only called, where the base of another class is not known": Program(
        "remove-unused-returned-value",
        {
            "main.py": """\
                import threading

                class Owner:
                    def __init__(self):
                        self._lock = threading.Lock()

                    def get(self, text):
                        def f():
                            with self._lock:
                                int(text)
                                unread = 1
                                return unread, 2

                        unread, b = f()  # |unread
                        return b

                class Child([Exception][0]):
                    pass

                print(Owner().get("1"), Child.__name__)
                """
        },
    ),
    "a parameter, in a moved function, where only a default value is warnings.warn": Program(
        "move-to-module",
        {
            "other.py": "",
            "main.py": """\
                import other
                import warnings
                def close(show=warnings.warn):
                    show("closed")
                def first(largest):  # |first
                    return largest(1, 2)
                print(first(max))
                """,
        },
        {"target": "other"},
    ),
    "len under another name, for Move to Module": Program(
        "move-to-module",
        {
            "other.py": "from builtins import len as size\n",
            "main.py": """\
                import other
                import logging
                from builtins import len as size
                def first():  # |first
                    return size("x")
                logging.warning(first())
                """,
        },
        {"target": "other"},
    ),
    "len under another name between the occurrences of an attribute": Program(
        "extract-variable",
        {
            "main.py": """\
                from builtins import len as size
                class Item:
                    def __init__(self):
                        self.name = "a"
                def show(item, items):
                    first = item.name  # [item.name]
                    count = size(items)
                    return first, count, item.name
                print(show(Item(), []))
                """
        },
        {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
    ),
    "a lock of a class where others are subclasses of another class": Program(
        "remove-unused-returned-value",
        {
            "main.py": """\
                import threading
                from builtins import len as s

                class Owner:
                    def __init__(self):
                        self._lock = threading.Lock()

                    def get(self, text):
                        def f():
                            with self._lock:
                                s(text)
                                unread = 1
                                return unread, 2

                        unread, b = f()  # |unread
                        return b

                class Other:
                    pass
                Base = Other
                class Child(Other):
                    pass

                print(Owner().get("a"), Child.__name__)
                """
        },
    ),
    "len in a variable, for Add Type Annotation": Program(
        "add-type-annotation",
        {
            "main.py": """\
                size = len

                def price(value):  # |value
                    return value

                print(price(size("ab")))
                """
        },
        {"type": "int"},
    ),
    "len as an attribute of builtins, for Add Type Annotation": Program(
        "add-type-annotation",
        {
            "main.py": """\
                import builtins
                def price(value):  # |value
                    return value
                print(builtins.len([price]))
                """
        },
        {"type": "int"},
    ),
    "inspect that only tells functions apart": Program(
        "add-type-annotation",
        {
            "main.py": """\
                import inspect as other
                def price(value):  # |value
                    return value
                print(other.isfunction(price))
                """
        },
        {"type": "int"},
    ),
    "the setter of a property": Program(
        "add-type-annotation",
        {
            "main.py": """\
                class Order:
                    @property
                    def price(self):
                        return self._price
                    @price.setter
                    def price(self, value):  # |value
                        self._price = value
                order = Order()
                order.price = 1
                print(order.price)
                """
        },
        {"type": "int"},
    ),
    "a dataclass with a base of the standard library": Program(
        "add-type-annotation",
        {
            "main.py": """\
                import collections
                import dataclasses
                class Order:
                    def __init__(self, value):  # |value
                        self.value = value
                @dataclasses.dataclass
                class Other(collections.OrderedDict):
                    pass
                print(Order(1).value, Other.__name__)
                """
        },
        {"type": "int"},
        since=(3, 7),
    ),
    "len of a parameter, in an inlined function, where a variable holds sys._getframe": Program(
        "inline-function",
        {
            "main.py": """\
                import sys
                frames = [sys._getframe]
                def size(items):
                    return len(items)
                def show():
                    return size([1])  # [size([1])]
                print(show(), len(frames))
                """
        },
    ),
    "a parameter given to a call, in an inlined function, where a class is an Enum": Program(
        "inline-function",
        {
            "colors.py": """\
                import enum
                class Color(enum.Enum):
                    RED = 1
                RED = isinstance(Color.RED, enum.Enum)
                """,
            "main.py": """\
                from colors import RED
                def smallest(items):
                    return sorted(items)[0]
                def show():
                    return smallest([2, 1])  # [smallest([2, 1])]
                print(show(), RED)
                """,
        },
    ),
    "an index given to a call, in an inlined function, where a variable holds sys._getframe": Program(
        "inline-function",
        {
            "main.py": """\
                import sys
                frames = [sys._getframe]
                def first(key):
                    return sorted("ba"[key:])
                def show():
                    return first(0)  # [first(0)]
                print(show(), len(frames))
                """
        },
    ),
    "setattr in a variable that sets an attribute of another object": Program(
        "extract-variable",
        {
            "main.py": """\
                other = setattr
                class Item:
                    def __init__(self):
                        self.name = "a"
                def show(item, item_2):
                    first = item.name  # [item.name]
                    other(item_2, "name", "b")
                    return first, item.name
                print(show(Item(), Item()))
                """
        },
        {"newName": "n", "allOccurrences": True, "allowAttributeReads": True},
    ),
    "a function of Python in an extracted method, where a class is an Enum": Program(
        "extract-method",
        {
            "kinds.py": """\
                import enum
                class Kind(enum.Enum):
                    A = 1
                NAME = Kind.A.name
                """,
            "main.py": """\
                import ast
                from kinds import NAME
                WORDS = ["walk"]
                def count(tree):
                    # [
                    found = list(ast.walk(tree))
                    # ]
                    return len(found)
                print(count(ast.parse("1")), WORDS, NAME)
                """,
        },
        {"newName": "nodes_of"},
    ),
}


@pytest.mark.parametrize("name", HARMLESS)
def test_a_harmless_function_under_another_name_is_accepted(name, tmp_path):
    program = HARMLESS[name]
    program.skip_unless_python_fits()
    files, selection_file, selection = strip_markers_from_files(program.files)
    write_tree(tmp_path, files)
    refactoring = REFACTORINGS[program.refactoring]
    request = refactoring.make_request(selection_file, selection, program.options)

    result = refactoring.run(request, Workspace.load(tmp_path))

    assert not isinstance(result, Refused), result.reasons
