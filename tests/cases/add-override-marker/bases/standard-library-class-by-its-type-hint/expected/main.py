from typing import Dict, Generic, TypeVar
from _override import override

T = TypeVar("T")


class Prices(Dict[str, T], Generic[T]):
    @override
    def values(self):
        return [1]


assert Prices().values() == [1]
