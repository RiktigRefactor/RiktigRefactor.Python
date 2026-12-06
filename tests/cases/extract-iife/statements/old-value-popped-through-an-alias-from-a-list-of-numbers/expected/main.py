log = []


def f():
    box = [1, 2]
    alias = box
    x = alias.pop()
    def _extracted1():
        x = None
        log.append("after")
        return x
    x = _extracted1()
    return box


assert f() == [1]
assert log == ["after"]
