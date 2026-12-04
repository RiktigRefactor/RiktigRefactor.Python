log = []


class Res:
    def __init__(self, name):
        self.name = name

    def __del__(self):
        log.append(self.name)


def f():
    second = Res(2)
    first = Res(1)
    # [
    log.append(second.name)
    first = second = None
    # ]
    return first, second


f()
print(log)
assert log == [2, 1, 2]
