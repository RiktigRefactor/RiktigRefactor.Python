log = []


class Noisy:
    def __del__(self):
        log.append("freed")


class Box:
    def __init__(self, content):
        self.content = content


def f():
    def _extracted1():
        box = Box(Noisy())
        size = len([box])
        return box, size
    box, size = _extracted1()
    log.append("after")
    return size


assert f() == 1
assert log == ["after", "freed"]
