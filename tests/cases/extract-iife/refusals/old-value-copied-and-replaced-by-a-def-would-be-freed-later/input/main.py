log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    x = [Res()].copy()
    # [
    def x():
        pass
    log.append("after")
    # ]


f()

print(log)
assert log == ["freed", "after"]
