from typing import Protocol, runtime_checkable

import lib


@runtime_checkable
class Plugin(Protocol):
    def describe(self): ...


assert isinstance(lib, Plugin)
