def fields(a, b):
    class Options:
        name: str = "x"
        if a:
            if b:
                size: int = 1

    return list(Options.__annotations__), hasattr(Options, "size")


assert fields(1, 1) == (["name", "size"], True)
assert fields(1, 0)[1] is False
