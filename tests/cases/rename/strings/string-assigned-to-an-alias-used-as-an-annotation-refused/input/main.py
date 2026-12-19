import typing


class Foo:  # |Foo
    pass


Alias = "Foo"


def f(x: Alias):
    pass


assert typing.get_type_hints(f)["x"] is Foo
