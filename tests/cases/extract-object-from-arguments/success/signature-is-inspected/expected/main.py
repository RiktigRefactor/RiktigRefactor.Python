import inspect
from inspect import signature
from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteLine:
    price: object
    qty: object


def quote(quote_line: QuoteLine):
    return quote_line.price * quote_line.qty


assert quote(QuoteLine(2, 3)) == 6
assert inspect.signature(quote).return_annotation is inspect.Signature.empty
assert signature(quote).return_annotation is inspect.Signature.empty
assert quote.__name__.isidentifier()
