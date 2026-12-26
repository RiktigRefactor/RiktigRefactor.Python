import abc
import enum
from typing import Dict, Generic, TypeVar

T = TypeVar("T")


class Color(enum.Enum):
    RED = 1

    def total(self):  # |total
        return self.value

    def __str__(self):
        return str(self.total())


class Shop(abc.ABC):
    def total(self):
        return 7


assert str(Color.RED) == "1"
assert str(Color(1)) == "1"
assert Shop().total() == 7
