log = []


class Res:
    def __del__(self):
        log.append("freed")


def f(holder):
    held = holder.pop()
    # [
    held = other = 0
    log.append("after")
    # ]


f([Res()])

print(log)
assert log == ["freed", "after"]
