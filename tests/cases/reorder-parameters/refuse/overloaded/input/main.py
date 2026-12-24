import typing


@typing.overload
def subtract(a: int, b: int) -> int: ...


@typing.overload
def subtract(a: float, b: int) -> float: ...


def subtract(a, b):  # |subtract
    return a - b


assert subtract(5, 3) == 2
