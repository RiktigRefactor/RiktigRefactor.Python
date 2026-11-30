from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteLine:
    price: object
    qty: object = 1


class Order:
    def __init__(self, sku, quote_line: QuoteLine):
        super().__init__()
        self.line = [sku, quote_line.price * quote_line.qty]

    def doubled(self):
        return Order(self.line[0], QuoteLine(self.line[1], 2))
