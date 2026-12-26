class Kind:
    def __bool__(self):
        calls.append("bool")
        return False


def cost(kind):
    price = 35
    if kind:
        price = 0
    else:  # |else
        pass
    return price


calls = []
assert [cost(Kind()), cost(1), calls] == [35, 0, ["bool"]]
