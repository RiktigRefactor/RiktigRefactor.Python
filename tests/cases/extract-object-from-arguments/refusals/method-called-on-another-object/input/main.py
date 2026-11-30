class _Order:
    def _quote(self, price, qty):  # |_quote
        return price * qty


assert _Order()._quote(2, 3) == 6
