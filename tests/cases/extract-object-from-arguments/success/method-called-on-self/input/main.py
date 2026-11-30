class _Order:
    def __init__(self, sku):
        self.sku = sku

    def _quote(self, price: int, qty: int = 1):  # |_quote
        return [self.sku, price * qty]

    def total(self):
        return self._quote(2, qty=3)[1] + self._quote(4)[1]


assert _Order("a").total() == 10
