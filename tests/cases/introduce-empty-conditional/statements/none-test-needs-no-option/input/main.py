class Odd:
    def __eq__(self, other):
        raise AssertionError("not called")


def pick(name, other):
    return other or name  # |return


assert pick(None, "x") == "x"
assert isinstance(pick(Odd(), None), Odd)
