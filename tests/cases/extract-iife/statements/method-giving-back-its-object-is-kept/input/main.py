log = []


class Res:
    def me(self):
        return self

    def __del__(self):
        log.append("freed")


def f():
    # [
    held = Res().me()
    log.append("made")
    # ]
    log.append("end")


f()
print(log)
assert log == ["made", "end", "freed"]
