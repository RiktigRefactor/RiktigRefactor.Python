log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    x = [Res()].copy()
    # [
    x, y = 1, 2
    log.append("after")
    # ]


f()

print(log)
assert log == ["freed", "after"]
