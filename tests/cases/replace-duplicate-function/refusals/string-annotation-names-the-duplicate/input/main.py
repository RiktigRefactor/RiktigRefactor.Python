import typing
from typing import Annotated


def is_positive(number):  # keep: |is_positive
    return number > 0


def positive(number):  # |positive
    return number > 0


def run(value: "Annotated[int, positive]" = 1):
    return positive(value)


metadata = typing.get_type_hints(run, include_extras=True)["value"].__metadata__
assert metadata[0](1) and run(1)
