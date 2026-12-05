log = []


class Res:
    def __del__(self):
        log.append("freed")


def f(holder):
    held = holder.pop()
    # [
    for held in range(2):
        pass
    log.append("after")
    # ]


f([Res()])

print(log)
assert log == ["freed", "after"]
