"""Each role of an occurrence has the kind of node that the typed properties of `Occurrence` promise."""

import textwrap

from riktigrefactor import Workspace
from riktigrefactor.instance_attributes import ATTRIBUTE_ROLES
from riktigrefactor.semantics import OccurrenceRole, SymbolKind, analyze_workspace

PROGRAM = textwrap.dedent("""\
    import lib
    import lib.part as part
    from lib import price as cost, other

    class Order(lib.Base, metaclass=type):
        size = 1
        copy = size

        def total(self, first, *rest, key=1, **more):
            self.count = first.count
            self.count += 1
            del self.count
            return lib.price(key=rest, price=cost)

    async def wait(order):
        order.total(key=other)

    print(part.price, (lambda one: one)(1))
    """)


def _occurrences():
    workspace = Workspace.from_texts(
        "/project",
        {
            "main.py": PROGRAM,
            "lib/__init__.py": "class Base: pass\nother = 1\ndef price(key, price): pass\n",
            "lib/part.py": "price = 1\n",
        },
    )
    return analyze_workspace(workspace).occurrences


def _with_role(*roles):
    found = [o for o in _occurrences() if o.role in roles]
    assert {o.role for o in found} == set(roles)
    return found


def test_an_attribute():
    for occurrence in _with_role(*ATTRIBUTE_ROLES):
        assert occurrence.attribute_node is occurrence.node


def test_every_symbol_of_an_attribute_is_of_an_attribute_and_not_of_a_keyword():
    found = [o for o in _occurrences() if o.symbol.kind is SymbolKind.ATTRIBUTE]

    assert {o.source_name for o in found} == {"count", "total"}
    assert all(o.attribute_node is o.node for o in found)


def test_a_read():
    for occurrence in _with_role(OccurrenceRole.READ, OccurrenceRole.ATTRIBUTE_READ):
        assert occurrence.expression_node is occurrence.node


def test_a_parameter():
    for occurrence in _with_role(OccurrenceRole.PARAMETER):
        assert occurrence.parameter_node is occurrence.node


def test_an_import():
    for occurrence in _with_role(
        OccurrenceRole.IMPORT_BINDING, OccurrenceRole.IMPORT_SOURCE_NAME
    ):
        assert occurrence.import_node is occurrence.node


def test_the_definition_of_a_function():
    found = [
        o
        for o in _with_role(OccurrenceRole.DEFINITION)
        if o.source_name in ("total", "wait", "price")
    ]

    assert [o.function_node.name for o in found] == ["price", "total", "wait"]
