import typing


def f[T](x: "T") -> int:  # |T
    return x


assert typing.get_type_hints(f)["x"] is f.__type_params__[0]
