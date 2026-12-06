log = []


class Res:
    def __del__(self):
        log.append("freed")


def f(x):
    # [
    x = None
    log.append("after")
    # ]


f({"k": Res()}.get("k"))

print(log)
assert log == ["freed", "after"]
