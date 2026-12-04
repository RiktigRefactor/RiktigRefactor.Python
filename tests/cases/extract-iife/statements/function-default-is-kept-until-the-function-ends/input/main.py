log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    # [
    held = lambda res=Res(): res
    log.append("made")
    # ]
    log.append("end")


f()
print(log)
assert log == ["made", "end", "freed"]
