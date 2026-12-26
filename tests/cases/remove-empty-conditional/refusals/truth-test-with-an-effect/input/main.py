calls = []


class Items:
    def __len__(self):
        calls.append("len")
        return 0


def use(items):
    if items:  # |if
        pass
    return 1


assert use(Items()) == 1
assert calls == ["len"]
