log = []


def f():
    box = [1, 2]
    alias = box
    x = alias.pop()
    # [
    x = None
    log.append("after")
    # ]
    return box


assert f() == [1]
assert log == ["after"]
