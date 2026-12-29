"""A builtin is one symbol however the program reaches it, so what holds for its bare name holds for its other names."""

from __future__ import annotations

import ast
import sys

import pytest
from semantics_helpers import analyze_files, analyze_source, occurrences_named
from test_cases import REFACTORINGS, strip_markers_from_files, write_tree

from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_set_from_outside import why_name_may_not_be_the_builtin
from riktigrefactor.protocol import Refused
from riktigrefactor.semantics import OccurrenceRole as Role
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.workspace import Workspace

THE_BUILTIN = Symbol(SymbolKind.BUILTIN, "", (), "getattr")
THE_MODULE = Symbol(SymbolKind.EXTERNAL, "builtins", (), "")


def _origin_of_the_last_expression(files):
    bindings = analyze_files(files)
    file = bindings.workspace.file("main.py")
    statement = file.tree.body[-1]
    assert isinstance(statement, ast.Expr)
    context = AnalyzedWorkspace(bindings.workspace, bindings)
    return origin_of_expression(context, file, statement.value)


@pytest.mark.parametrize(
    "program",
    [
        "getattr",
        "from builtins import getattr\ngetattr",
        "from builtins import getattr as g\ng",
        "import builtins\nbuiltins.getattr",
        "import builtins as b\nb.getattr",
        "from builtins import *\ngetattr",
        "from lib import g\ng",
        "from lib import *\ng",
        "import lib\nlib.g",
        "import lib\nlib.b.getattr",
        "from lib import b as c\nc.getattr",
        "__builtins__.getattr",
    ],
)
def test_every_route_leads_to_the_same_symbol(program):
    library = "import builtins as b\nfrom builtins import getattr as g\n"

    origin = _origin_of_the_last_expression({"main.py": program, "lib.py": library})

    assert origin == THE_BUILTIN


@pytest.mark.parametrize(
    "program, expected",
    [
        ("import builtins as b\nb", THE_MODULE),
        (
            "from builtins import no_such_name as n\nn",
            Symbol(SymbolKind.EXTERNAL, "builtins", (), "no_such_name"),
        ),
        (
            "import builtins\nbuiltins.no_such_name",
            Symbol(SymbolKind.EXTERNAL, "builtins", (), "no_such_name"),
        ),
        (
            "from builtins import __name__ as n\nn",
            Symbol(SymbolKind.EXTERNAL, "builtins", (), "__name__"),
        ),
        ("str.join", Symbol(SymbolKind.ATTRIBUTE, "", (), "join")),
        (
            "import builtins\nbuiltins.str.join",
            Symbol(SymbolKind.ATTRIBUTE, "", (), "join"),
        ),
        ("__builtins__ = other\n__builtins__.getattr", None),
    ],
)
def test_what_is_no_builtin(program, expected):
    origin = _origin_of_the_last_expression({"main.py": program})

    if expected is None:
        assert origin != THE_BUILTIN
    else:
        assert origin == expected


def test_a_star_import_does_not_change_what_is_imported_from_builtins():
    bindings = analyze_files(
        {
            "lib.py": "def len(x): ...\n",
            "main.py": "from lib import *\nfrom builtins import len as size\nlen\n",
        }
    )
    [function] = occurrences_named(bindings, "len", Role.DEFINITION, "lib.py")
    [imported] = occurrences_named(bindings, "len", Role.IMPORT_SOURCE_NAME)
    [read] = occurrences_named(bindings, "len", Role.READ)

    uses = bindings.occurrences_with_origin(function.symbol)

    assert read in uses
    assert imported not in uses


@pytest.mark.parametrize(
    "other",
    [
        "import builtins\nbuiltins.len = fake",
        "import builtins as b\nb.len = fake",
        "import builtins as b\nb.len += fake",
        "import builtins\ndel builtins.len",
        "from builtins import setattr as s\nimport builtins\ns(builtins, 'len', fake)",
        "__builtins__.len = fake",
        "from lib import b\nb.len = fake",
    ],
)
def test_a_builtin_that_the_program_replaces_is_not_trusted(other):
    bindings = analyze_files(
        {
            "main.py": "len\n",
            "other.py": other,
            "lib.py": "import builtins as b\n",
        }
    )
    [read] = occurrences_named(bindings, "len", Role.READ)
    context = AnalyzedWorkspace(bindings.workspace, bindings)

    assert why_name_may_not_be_the_builtin(context, read) is not None


def test_using_other_builtins_by_other_routes_leaves_a_builtin_trusted():
    bindings = analyze_files(
        {
            "main.py": "len\n",
            "other.py": "import builtins as b\nfrom builtins import len as size\nb.print(size(''))",
        }
    )
    [read] = occurrences_named(bindings, "len", Role.READ)
    context = AnalyzedWorkspace(bindings.workspace, bindings)

    assert why_name_may_not_be_the_builtin(context, read) is None


def test_a_name_that_the_program_adds_to_builtins_is_no_builtin():
    bindings = analyze_source(
        """
        import builtins
        builtins._ = str
        from builtins import _ as translated
        translated("a")
        """
    )
    [read] = occurrences_named(bindings, "translated", Role.READ)

    assert bindings.origin_of(read.symbol).kind is SymbolKind.EXTERNAL


@pytest.mark.parametrize("builtin_is_replaced", [False, True])
@pytest.mark.parametrize("call", ["print(amount=1)", "builtins.print(amount=1)"])
def test_whose_parameter_a_keyword_names(call, builtin_is_replaced):
    replace_it = 'setattr(builtins, "print", show)' if builtin_is_replaced else ""
    bindings = analyze_source(
        f"""
        import builtins
        def show(amount): ...
        {replace_it}
        {call}
        """
    )
    [keyword] = occurrences_named(bindings, "amount", Role.KEYWORD_ARGUMENT)

    if builtin_is_replaced:
        assert keyword.symbol.kind is SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE
    else:
        assert keyword.symbol.kind is SymbolKind.KEYWORD_OF_BUILTIN


def _refactor(directory, refactoring, options, files):
    files, selection_file, selection = strip_markers_from_files(files)
    write_tree(directory, files)
    refactoring = REFACTORINGS[refactoring]
    request = refactoring.make_request(selection_file, selection, options)
    return refactoring.run(request, Workspace.load(directory))


AMOUNT = {"newName": "amount"}
HARMLESS = {
    "a base class": (
        "rename",
        AMOUNT,
        "import builtins as b\n"
        "class Order(b.object):\n"
        "    def total(self):  # |total\n"
        "        return 1\n"
        "print(Order().total())\n",
    ),
    "a call that passes no keywords on": (
        "rename",
        AMOUNT,
        "from builtins import max as largest\n"
        "def cost(total):  # |total\n"
        "    return total\n"
        "print(largest([1, 2], key=cost))\n",
    ),
    "a type whose evaluation has no effect": (
        "reorder-parameters",
        {"parameters": ["b", "a"]},
        "from builtins import list as List, tuple as Tuple\n"
        "def show(a: List[int], b: Tuple[int, ...]):  # |show\n"
        "    return a, b\n"
        "print(show([1], (2,)))\n",
    ),
    "a call that changes nothing": (
        "extract-variable",
        {"newName": "price", "allOccurrences": True, "allowFewerEvaluations": True},
        "from builtins import len as size\n"
        "def show(prices):\n"
        '    first = prices["a"]  # [prices["a"]]\n'
        '    count = size("ab")\n'
        '    return first, prices["a"], count\n'
        'print(show({"a": 1}))\n',
    ),
}


@pytest.mark.parametrize("what_the_builtin_is", HARMLESS)
def test_a_harmless_builtin_is_accepted_by_another_name(what_the_builtin_is, tmp_path):
    refactoring, options, main = HARMLESS[what_the_builtin_is]
    if refactoring == "reorder-parameters" and sys.version_info < (3, 9):
        pytest.skip("`list[int]` is new in Python 3.9")

    result = _refactor(tmp_path, refactoring, options, {"main.py": main})

    assert not isinstance(result, Refused), result.reasons


def test_introduce_parameter_knows_an_imported_builtin_at_a_call_that_does_not_import_it(
    tmp_path,
):
    files = {
        "main.py": "import lib\nprint(lib.show())\n",
        "lib.py": "from builtins import len\ndef show():\n    return len  # [len]\n",
    }

    result = _refactor(tmp_path, "introduce-parameter", {"newName": "size"}, files)

    assert not isinstance(result, Refused), result.reasons


def test_a_call_that_keeps_no_list_leaves_dunder_all_known(tmp_path):
    files = {
        "main.py": "import builtins as b\nimport lib\nprint(b.len(lib.__all__))\n",
        "lib.py": '__all__ = ["rate"]\nrate = 1\ndef total(): ...  # |total\n',
    }

    result = _refactor(tmp_path, "rename", AMOUNT, files)

    assert not isinstance(result, Refused), result.reasons


@pytest.mark.parametrize(
    "what_the_builtin_is, replace_it",
    [
        (
            "a type whose evaluation has no effect",
            "builtins.list = builtins.tuple = print",
        ),
        ("a call that changes nothing", "builtins.len = print"),
    ],
)
def test_a_builtin_that_is_replaced_before_it_is_imported_is_refused(
    what_the_builtin_is, replace_it, tmp_path
):
    refactoring, options, main = HARMLESS[what_the_builtin_is]
    files = {
        "main.py": "import patches\n" + main,
        "patches.py": f"import builtins\n{replace_it}\n",
    }

    result = _refactor(tmp_path, refactoring, options, files)

    assert isinstance(result, Refused)


@pytest.mark.parametrize(
    "imported, use",
    [
        ("from builtins import vars as v", "v(Order())"),
        ("from builtins import getattr as g", 'g(Order(), "to" + "tal")'),
        ("import builtins as b", "b.vars(Order())"),
        ("import builtins as b", 'b.setattr(Order(), "to" + "tal", 2)'),
        ("", "__builtins__.vars(Order())"),
    ],
)
def test_a_builtin_that_finds_attributes_by_their_names_is_refused_by_another_name(
    imported, use, tmp_path
):
    main = (
        f"{imported}\n"
        "class Order:\n"
        "    def __init__(self):\n"
        "        self.total = 1  # |total\n"
        "    def get(self):\n"
        "        return self.total\n"
        f"print(Order().get(), {use})\n"
    )

    result = _refactor(tmp_path, "rename", AMOUNT, {"main.py": main})

    assert isinstance(result, Refused)


@pytest.mark.parametrize(
    "main",
    [
        "from builtins import getattr  # |getattr\n",
        "from builtins import getattr as g  # |getattr\n",
        'from builtins import getattr\ngetattr(1, "real")  # |getattr\n',
        'import builtins as b\nb.getattr(1, "real")  # |getattr\n',
    ],
)
def test_a_builtin_is_not_renamed_by_any_name_that_python_gives_it(main, tmp_path):
    result = _refactor(tmp_path, "rename", {"newName": "other"}, {"main.py": main})

    assert isinstance(result, Refused)
    assert result.reasons[0].code in ("not-renameable", "attribute-not-supported")
