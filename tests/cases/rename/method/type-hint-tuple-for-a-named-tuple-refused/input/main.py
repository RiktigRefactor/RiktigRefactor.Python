from typing import NamedTuple


class Price(NamedTuple):
    cents: int

    def total(self) -> int:  # |total
        return self.cents


def show(price: tuple) -> int:
    return price.total()


assert show(Price(5)) == 5
