import typing


class Foo:  # |Foo
    pass


type Alias = "Foo"


def f(x: Alias.__value__):
    pass


assert typing.get_type_hints(f) == {"x": Foo}
