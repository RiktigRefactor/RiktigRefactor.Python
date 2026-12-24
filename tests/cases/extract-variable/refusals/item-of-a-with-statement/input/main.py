import contextlib


def names(path):
    with contextlib.nullcontext(path) as first, contextlib.nullcontext(path + "x") as second:  # [path + "x"]
        return first, second


assert names("a") == ("a", "ax")
