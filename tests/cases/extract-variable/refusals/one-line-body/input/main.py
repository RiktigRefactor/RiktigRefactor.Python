trace = []


def compute():
    trace.append("compute")
    return 1


def maybe(ready):
    if ready: return compute()  # [compute()]
    return 0


assert maybe(False) == 0
assert trace == []
