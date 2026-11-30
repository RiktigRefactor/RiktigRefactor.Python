class _Order:
    def __init__(self, price, qty):  # |__init__
        self.total = price * qty


make = _Order
assert make(2, 3).total == 6
