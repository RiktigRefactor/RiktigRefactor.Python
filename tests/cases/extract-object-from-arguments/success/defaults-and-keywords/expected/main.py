log = []


def note(value):
    log.append(value)
    return value


from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteLine:
    price: object
    qty: object = 1


def quote(sku, quote_line: QuoteLine, tax=0):
    return [sku, quote_line.price * quote_line.qty + tax]


assert quote(note("a"), QuoteLine(note(2), note(3))) == ["a", 6]
assert quote("b", QuoteLine(5)) == ["b", 5]
assert quote("c", quote_line=QuoteLine(qty=note(4), price=note(5)), tax=note(1)) == ["c", 21]
assert log == ["a", 2, 3, 4, 5, 1]
