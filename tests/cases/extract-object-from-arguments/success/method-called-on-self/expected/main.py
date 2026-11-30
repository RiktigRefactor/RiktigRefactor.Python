from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteLine:
    price: int
    qty: int = 1


class _Order:
    def __init__(self, sku):
        self.sku = sku

    def _quote(self, quote_line: QuoteLine):
        return [self.sku, quote_line.price * quote_line.qty]

    def total(self):
        return self._quote(quote_line=QuoteLine(2, qty=3))[1] + self._quote(QuoteLine(4))[1]


assert _Order("a").total() == 10
