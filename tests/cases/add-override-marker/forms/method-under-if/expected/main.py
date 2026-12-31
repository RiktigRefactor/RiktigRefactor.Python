import sys
from _override import override


class Price:
    def total(self):
        return 1


class Rounded(Price):
    if sys.version_info >= (3,):

        @override
        def total(self):
            return 2


assert Rounded().total() == 2
