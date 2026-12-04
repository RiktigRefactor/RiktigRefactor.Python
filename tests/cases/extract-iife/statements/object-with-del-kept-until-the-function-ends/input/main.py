log = []


class Noisy:
    def __del__(self):
        log.append("freed")


class Box:
    def __init__(self, content):
        self.content = content


def f():
    # [
    box = Box(Noisy())
    size = len([box])
    # ]
    log.append("after")
    return size


assert f() == 1
assert log == ["after", "freed"]
