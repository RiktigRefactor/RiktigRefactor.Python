log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    x = list({"k": Res()}.items())
    # [
    x = None
    log.append("after")
    # ]


f()

print(log)
assert log == ["freed", "after"]
