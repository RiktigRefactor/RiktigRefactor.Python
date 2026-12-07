import typing


class Foo:  # |Foo
    pass


name = "Foo"
Items = list[name]


def f(x: Items):
    pass


assert typing.get_type_hints(f)["x"].__args__[0] is Foo
