class Counter:
    def __init__(self):
        self.count = 0

    @property
    def next(self):
        self.count += 1
        return self.count


def join(b, a):
    return a, b


counter = Counter()
assert join(a=counter.next, b=counter.count) == (1, 1)
