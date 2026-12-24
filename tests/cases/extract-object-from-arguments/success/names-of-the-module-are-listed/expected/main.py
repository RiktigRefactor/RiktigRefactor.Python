from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteLine:
    price: object
    qty: object


def quote(quote_line: QuoteLine):
    return quote_line.price * quote_line.qty


assert quote(QuoteLine(2, 3)) == 6
assert "__name__" in sorted(globals())
assert globals()["__name__"] == "__main__"
assert len(dir()) > 3
