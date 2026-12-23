import sys

from riktigrefactor.module_attributes import (
    attributes_reaching_the_namespace,
    plain_attributes,
)


def test_the_attributes_that_take_a_name_or_give_the_namespace_are_found() -> None:
    expected = {
        "__dict__",
        "__getattribute__",
        "__setattr__",
        "__delattr__",
        "__dir__",
    }
    if sys.version_info >= (3, 7):
        expected.add("__getattr__")

    assert expected <= attributes_reaching_the_namespace()


def test_the_attributes_that_describe_the_module_are_plain() -> None:
    assert {
        "__name__",
        "__doc__",
        "__spec__",
        "__file__",
        "__class__",
    } <= plain_attributes()
    assert plain_attributes().isdisjoint(attributes_reaching_the_namespace())
