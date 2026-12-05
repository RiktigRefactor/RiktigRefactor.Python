import contextlib

log = []


class Res:
    def __del__(self):
        log.append("freed")


def f(holder):
    with contextlib.nullcontext(holder.pop()) as held:
        pass
    # [
    held = None
    log.append("after")
    # ]


f([Res()])

print(log)
assert log == ["freed", "after"]
