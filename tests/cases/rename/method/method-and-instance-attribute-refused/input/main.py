class Order:
    def __init__(self, fixed):
        if fixed:
            self.total = lambda: 5

    def total(self):  # |total
        return 3


assert Order(True).total() == 5
assert Order(False).total() == 3
