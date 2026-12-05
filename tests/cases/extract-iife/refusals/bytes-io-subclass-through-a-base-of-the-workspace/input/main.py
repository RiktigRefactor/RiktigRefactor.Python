import io

log = []


class Buffer(io.BytesIO):
    pass


class R(Buffer):
    def close(self):
        log.append("freed")
        super().close()


def f():
    x = R()
    # [
    x = 0
    log.append("after")
    # ]
    return x


f()
assert log == ["freed", "after"]
