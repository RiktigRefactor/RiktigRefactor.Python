log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    for _ in range(1):
        x = [Res()].copy()
        # [
        x = None
        log.append("after")
        # ]


f()

print(log)
assert log == ["freed", "after"]
