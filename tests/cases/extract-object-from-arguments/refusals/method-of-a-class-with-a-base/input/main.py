class _Base:
    def total(self):
        return self._quote(2, 3)


class _Order(_Base):
    def _quote(self, price, qty):  # |_quote
        return price * qty


assert _Order().total() == 6
