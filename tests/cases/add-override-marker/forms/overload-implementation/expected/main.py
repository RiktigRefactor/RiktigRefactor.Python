from typing import overload
from _override import override


class Price:
    def total(self, tax=None):
        return 1


class Rounded(Price):
    @overload
    def total(self):
        ...

    @overload
    def total(self, tax):
        ...

    @override
    def total(self, tax=None):
        return 2


assert Rounded().total() == 2
