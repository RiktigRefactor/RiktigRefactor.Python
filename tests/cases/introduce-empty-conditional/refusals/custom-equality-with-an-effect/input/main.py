calls = []


class Item:
    def __eq__(self, other):
        calls.append(other)
        return True


def use(item):
    return 1  # |return


assert use(Item()) == 1
assert calls == []
