class _Order:
    def _quote(self, price, qty):  # |_quote
        return price * qty

    def total(self):
        return self._quote(1, 1) + getattr(self, "_quote")(2, 3)


assert _Order().total() == 7
