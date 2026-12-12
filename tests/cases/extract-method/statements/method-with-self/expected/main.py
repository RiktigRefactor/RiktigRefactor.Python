def extracted(self, a):
    self.values.append(a)
    self.values.append(a + 1)

class Counter:
    def __init__(self):
        self.values = []

    def add_two(self, a):
        extracted(self, a)
        return len(self.values)


assert Counter().add_two(1) == 2
