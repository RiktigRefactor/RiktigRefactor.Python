log = []


class Res:
    def __enter__(self):
        return self

    def __exit__(self, *exception):
        pass

    def __del__(self):
        log.append("freed")


def f():
    with Res() as held:
        pass
    # [
    held = None
    log.append("after")
    # ]
    log.append("end")


f()
print(log)
assert log == ["freed", "after", "end"]
