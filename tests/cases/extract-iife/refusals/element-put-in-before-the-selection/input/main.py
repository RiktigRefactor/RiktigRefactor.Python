log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    held = []
    held.append(Res())
    # [
    held = None
    log.append("after")
    # ]
    log.append("end")


f()
print(log)
assert log == ["freed", "after", "end"]
