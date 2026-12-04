log = []


class Res:
    def __del__(self):
        log.append("freed")


def make():
    res = Res()
    return lambda: res


def f():
    # [
    held = property(make())
    log.append("made")
    # ]
    log.append("end")


f()
print(log)
assert log == ["made", "end", "freed"]
