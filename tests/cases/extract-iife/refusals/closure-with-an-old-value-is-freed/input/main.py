log = []


class Res:
    def __del__(self):
        log.append("freed")


def make():
    res = Res()
    return lambda: res


def f():
    held = make()
    # [
    held = None
    log.append("after")
    # ]
    log.append("end")


f()
print(log)
assert log == ["freed", "after", "end"]
