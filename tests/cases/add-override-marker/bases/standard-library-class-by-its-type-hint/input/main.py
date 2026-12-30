from typing import Dict, Generic, TypeVar
from _override import override

T = TypeVar("T")


class Prices(Dict[str, T], Generic[T]):
    def values(self):  # |values
        return [1]


assert Prices().values() == [1]
