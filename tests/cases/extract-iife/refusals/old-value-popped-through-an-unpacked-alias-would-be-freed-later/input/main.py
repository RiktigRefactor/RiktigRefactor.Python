log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    box = [Res()]
    (alias,) = [box]
    x = alias.pop()
    # [
    x = None
    log.append("after")
    # ]


f()

print(log)
assert log == ["freed", "after"]
