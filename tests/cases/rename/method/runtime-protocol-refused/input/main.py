from typing import Protocol, runtime_checkable


@runtime_checkable
class Priced(Protocol):
    def total(self): ...


class Order:
    def total(self):  # |total
        return 3


assert isinstance(Order(), Priced)
