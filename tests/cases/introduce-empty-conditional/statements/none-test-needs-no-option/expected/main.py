class Odd:
    def __eq__(self, other):
        raise AssertionError("not called")


def pick(name, other):
    if name is None and other is not None:
        pass
    else:
        pass
    return other or name


assert pick(None, "x") == "x"
assert isinstance(pick(Odd(), None), Odd)
