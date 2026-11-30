class _Order:
    def __new__(cls, price, qty):
        assert price > 0
        return super().__new__(cls)

    def __init__(self, price, qty):  # |__init__
        self.total = price * qty


assert _Order(2, 3).total == 6
