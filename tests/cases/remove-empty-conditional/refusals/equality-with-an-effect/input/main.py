calls = []


class Kind:
    def __eq__(self, other):
        calls.append(other)
        return False


def use(kind):
    if kind == "night":  # |if
        pass
    return 1


assert use(Kind()) == 1
assert calls == ["night"]
