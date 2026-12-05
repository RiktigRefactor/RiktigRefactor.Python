log = []


class Res:
    def __del__(self):
        log.append("freed")


def f(holder):
    for held in holder:
        pass
    holder.clear()
    # [
    held = None
    log.append("after")
    # ]


f([Res()])

print(log)
assert log == ["freed", "after"]
