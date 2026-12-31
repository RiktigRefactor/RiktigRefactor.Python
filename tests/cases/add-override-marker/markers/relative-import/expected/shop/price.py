from ._override import override
from .base import Price


class Rounded(Price):
    @override
    def total(self):
        return 2
