from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteLine:
    price: object
    qty: object = 1


def quote(sku, quote_line: QuoteLine):
    return [sku, quote_line.price * quote_line.qty]
