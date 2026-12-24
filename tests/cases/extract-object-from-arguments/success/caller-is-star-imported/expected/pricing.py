from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteLine:
    price: object
    qty: object


def quote(quote_line: QuoteLine):
    return quote_line.price * quote_line.qty
