import typing


class Foo:  # |Foo
    pass


type Alias = "Foo"


def f(x: Alias):
    pass


assert typing.evaluate_forward_ref(typing.ForwardRef(Alias.__value__, module=__name__)) is Foo
