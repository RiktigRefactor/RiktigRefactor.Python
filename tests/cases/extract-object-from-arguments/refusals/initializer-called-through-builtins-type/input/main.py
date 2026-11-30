import builtins


class _Order:
    def __init__(self, price, qty):  # |__init__
        self.total = price * qty


order = _Order(2, 3)
assert builtins.type(order)(4, 5).total == 20
