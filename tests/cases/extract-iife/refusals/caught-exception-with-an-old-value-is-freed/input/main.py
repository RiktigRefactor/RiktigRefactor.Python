log = []


class Res:
    def __del__(self):
        log.append("freed")


def fail():
    res = Res()
    raise ValueError(str(res is None))


def caught():
    try:
        fail()
    except ValueError as error:
        return error


def f():
    held = caught()
    # [
    held = None
    log.append("after")
    # ]
    log.append("end")


f()
print(log)
assert log == ["freed", "after", "end"]
