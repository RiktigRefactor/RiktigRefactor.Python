from dataclasses import dataclass
from _override import override


@dataclass(frozen=True)
class Price:
    amount: float

    def total(self):
        return self.amount


class Rounded(Price):
    @override
    def total(self):
        return round(self.amount)


assert Rounded(2.4).total() == 2
