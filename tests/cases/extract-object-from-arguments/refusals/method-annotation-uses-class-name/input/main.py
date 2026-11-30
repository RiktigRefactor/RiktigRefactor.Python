class _Order:
    Price = int

    def _quote(self, price: Price, qty: int):  # |_quote
        return price * qty

    def total(self):
        return self._quote(2, 3)


assert _Order().total() == 6
