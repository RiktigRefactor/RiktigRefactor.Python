class Counter:
    def __init__(self):
        self.count = 0

    @property
    def next(self):
        self.count += 1
        return self.count


def join(a, b):  # |join
    return a, b


counter = Counter()
assert join(counter.next, counter.count) == (1, 1)
