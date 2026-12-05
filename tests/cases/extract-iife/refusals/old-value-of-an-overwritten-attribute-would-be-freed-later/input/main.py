log = []


class Res:
    def __del__(self):
        log.append("freed")


def f(holder):
    held = getattr(holder, "a")
    holder.a = 0
    # [
    held = None
    log.append("after")
    # ]


class Holder:
    pass


h = Holder()
h.a = Res()
f(h)

print(log)
assert log == ["freed", "after"]
