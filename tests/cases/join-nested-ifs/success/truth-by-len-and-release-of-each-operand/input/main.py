events = []


class Items:
    def __init__(self, name, size):
        self.name = name
        self.size = size

    def __len__(self):
        events.append("len " + self.name)
        return self.size

    def __del__(self):
        events.append("del " + self.name)

    def __lt__(self, other):
        return Items(self.name + "<" + str(other), self.size)


def run(a, b, c, d):
    events.clear()
    if (Items("a", a) or Items("b", b)) and 1 < 2 < 3:  # |if
        if not not (Items("c", c) < 5) and Items("d", d):
            events.append("body")
    return " ".join(events)


assert run(0, 1, 1, 1) == "len a del a len b del b del c len c<5 del c<5 len d del d body"
assert run(0, 0, 1, 1) == "len a del a len b del b"
assert run(1, 1, 1, 1) == "len a del a del c len c<5 del c<5 len d del d body"
assert run(1, 1, 0, 1) == "len a del a del c len c<5 del c<5"
assert run(1, 1, 1, 0) == "len a del a del c len c<5 del c<5 len d del d"
