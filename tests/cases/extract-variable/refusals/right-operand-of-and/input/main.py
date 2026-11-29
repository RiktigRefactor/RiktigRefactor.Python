trace = []


def compute():
    trace.append("compute")
    return 1


def maybe(ready):
    return ready and compute()  # [compute()]


assert maybe(False) is False
assert trace == []
