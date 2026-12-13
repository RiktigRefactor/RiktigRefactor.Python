import typing

import prices


def describe(module: "prices"):
    pass


module = typing.get_type_hints(describe)["module"]
names = [name for name in vars(module) if name[0] != "_"]

assert names == ["price"]
