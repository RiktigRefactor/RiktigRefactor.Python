import typing


def first(a, b):  # |first
    return a


def annotated(x: "first(int, str)"):
    return x


assert typing.get_type_hints(annotated) == {"x": int}
