from collections import namedtuple


def set_module(name):
    def deco(f):
        f.__module__ = name
        return f

    return deco


@set_module("api")
def build():
    return namedtuple("P", "x")  # [namedtuple("P", "x")]


assert build().__module__ == "api"
