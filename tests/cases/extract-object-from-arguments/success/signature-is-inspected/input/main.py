import inspect
from inspect import signature


def quote(price, qty):  # |quote
    return price * qty


assert quote(2, 3) == 6
assert inspect.signature(quote).return_annotation is inspect.Signature.empty
assert signature(quote).return_annotation is inspect.Signature.empty
assert quote.__name__.isidentifier()
