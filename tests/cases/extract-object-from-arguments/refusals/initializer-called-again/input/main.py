class _Order:
    def __init__(self, price, qty):  # |__init__
        self.total = price * qty


order = _Order(2, 3)
order.__init__(4, 5)
assert order.total == 20
