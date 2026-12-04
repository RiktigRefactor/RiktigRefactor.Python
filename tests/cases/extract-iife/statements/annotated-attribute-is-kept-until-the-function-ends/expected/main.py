log = []


class Res:
    def __del__(self):
        log.append("freed")


class Box:
    def __init__(self):
        self.res: object = Res()


def f():
    def _extracted1():
        held = Box()
        log.append("made")
        return held
    held = _extracted1()
    log.append("end")


f()
print(log)
assert log == ["made", "end", "freed"]
