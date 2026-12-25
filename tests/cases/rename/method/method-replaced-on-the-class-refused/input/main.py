class Order:
    def total(self):  # |total
        return 3



Order.total = lambda self: 4
assert Order().total() == 4
