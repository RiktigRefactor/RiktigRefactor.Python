class Foo:  # |Foo
    pass


def describe(kind):
    return "a " + kind


assert describe("Foo") == "a Foo"
assert isinstance(Foo(), Foo)
