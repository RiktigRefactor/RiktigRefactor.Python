trace = []


def record():
    trace.append("record")
    return 1


def add(flag):
    if flag:
        x = 1
    try:
        return x + record()  # [record()]
    except UnboundLocalError:
        return None


assert add(False) is None
assert trace == []
