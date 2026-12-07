import typing


class Foo:  # |Foo
    pass


class Box[T]:
    pass


Alias = Box["Foo"]


def f(x: Alias):
    pass


assert typing.get_type_hints(f)["x"].__args__[0] is Foo
