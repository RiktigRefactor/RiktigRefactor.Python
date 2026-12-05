log = []


class Res:
    def __del__(self):
        log.append("freed")


def f(holder):
    held = holder["k"]
    del holder["k"]
    # [
    held = None
    log.append("after")
    # ]


f({"k": Res()})

print(log)
assert log == ["freed", "after"]
