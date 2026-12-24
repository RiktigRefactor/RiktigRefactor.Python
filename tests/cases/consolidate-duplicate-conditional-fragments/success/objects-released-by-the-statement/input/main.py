events = []


class Resource:
    def __init__(self, name):
        self.name = name

    def __bool__(self):
        events.append("test " + self.name)
        return True

    def __del__(self):
        events.append("release " + self.name)


def run(flag):
    del events[:]
    if flag and Resource("a"):  # |if
        held = Resource("b")
        held = None
    else:
        held = Resource("c")
        held = None
    events.append("end")
    return events[:]


assert run(True) == ["test a", "release a", "release b", "end"]
assert run(False) == ["release c", "end"]
