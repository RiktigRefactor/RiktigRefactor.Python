log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    def _extracted1():
        held = lambda res=Res(): res
        log.append("made")
        return held
    held = _extracted1()
    log.append("end")


f()
print(log)
assert log == ["made", "end", "freed"]
