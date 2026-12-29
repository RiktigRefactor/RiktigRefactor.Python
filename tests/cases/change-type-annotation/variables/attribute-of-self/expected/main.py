class Counter:
    def __init__(self):
        self.count: int = 0

    def add(self):
        self.count += 1


counter = Counter()
counter.add()
assert counter.count == 1
