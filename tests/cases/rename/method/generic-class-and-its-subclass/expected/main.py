from typing import Dict, Generic, TypeVar

T = TypeVar("T")


class Box(Generic[T]):
    def amount(self):
        return 1

    def label(self):
        return str(self.amount())


class Prices(Dict[str, int]):
    def total(self):
        return sum(self.values())


class BigBox(Box[int]):
    def amount(self):
        return 2


assert Box().label() == "1"
assert BigBox().label() == "2"
assert Prices(a=3).total() == 3
