log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    box = {1: Res()}
    alias = box
    x = alias.pop(1)
    # [
    x = None
    log.append("after")
    # ]


f()

print(log)
assert log == ["freed", "after"]
