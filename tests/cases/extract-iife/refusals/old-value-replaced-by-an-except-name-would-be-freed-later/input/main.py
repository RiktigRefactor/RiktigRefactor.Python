log = []


class Res:
    def __del__(self):
        log.append("freed")


def f(holder):
    held = holder.pop()
    # [
    try:
        raise ValueError
    except ValueError as held:
        pass
    log.append("after")
    # ]


f([Res()])

print(log)
assert log == ["freed", "after"]
