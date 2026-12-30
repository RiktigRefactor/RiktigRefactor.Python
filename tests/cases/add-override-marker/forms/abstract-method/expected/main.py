from abc import ABC, abstractmethod
from _override import override


class Price(ABC):
    @abstractmethod
    def total(self):
        ...


class Taxed(Price):
    @abstractmethod
    @override
    def total(self):
        return 1


class Rounded(Taxed):
    def total(self):
        return super().total() + 1


assert Rounded().total() == 2
try:
    Taxed()
except TypeError:
    pass
else:
    raise AssertionError("total is not abstract any more")
