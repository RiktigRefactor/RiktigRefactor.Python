import typing


class Foo:  # |Foo
    pass


def annotate(function, kind):
    function.__annotations__ = {"x": kind}
    return function


def f(x):
    pass


annotate(f, "Foo")
assert typing.get_type_hints(f)["x"] is Foo
