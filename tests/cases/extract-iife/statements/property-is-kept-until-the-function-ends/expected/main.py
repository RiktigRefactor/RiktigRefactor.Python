log = []


class Res:
    def __del__(self):
        log.append("freed")


def make():
    res = Res()
    return lambda: res


def f():
    def _extracted1():
        held = property(make())
        log.append("made")
        return held
    held = _extracted1()
    log.append("end")


f()
print(log)
assert log == ["made", "end", "freed"]
