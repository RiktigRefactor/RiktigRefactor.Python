calls = []


class Items:
    def __len__(self):
        calls.append("len")
        return 0


def use(items):
    return 1  # |return


assert use(Items()) == 1
assert calls == []
