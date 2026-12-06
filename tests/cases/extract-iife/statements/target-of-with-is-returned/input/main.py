log = []


class Res:
    def __init__(self, n):
        self.n = n

    def __del__(self):
        log.append(f"free {self.n}")


class Holder:
    def __enter__(self):
        return Res(1)

    def __exit__(self, *exc):
        return None


def f():
    h = Holder()
    # [
    with h as r:
        pass
    # ]
    log.append("after")


f()

print(log)
assert log == ["after", "free 1"]
