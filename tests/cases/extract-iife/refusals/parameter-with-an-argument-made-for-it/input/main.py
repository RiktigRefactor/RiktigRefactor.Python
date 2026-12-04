log = []


class Res:
    def __del__(self):
        log.append("freed")


def f(held):
    # [
    held = None
    log.append("after")
    # ]
    log.append("end")


f(Res())
print(log)
assert log == ["freed", "after", "end"]
