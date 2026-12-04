log = []


class Res:
    def __del__(self):
        log.append("freed")


class Box:
    def __init__(self):
        self.res: object = Res()


def f():
    # [
    held = Box()
    log.append("made")
    # ]
    log.append("end")


f()
print(log)
assert log == ["made", "end", "freed"]
