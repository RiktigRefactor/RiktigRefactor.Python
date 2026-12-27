class Order:
    @property
    def total(self):  # |total
        return 3


Order.total = 5
assert Order().total == 5
