from __future__ import annotations

import dataclasses
from typing import ClassVar as CV  # |CV


def make():
    from typing import ClassVar as CV

    @dataclasses.dataclass
    class A:
        a: int
        b: CV[int] = 0

    return A


assert [f.name for f in dataclasses.fields(make())] == ["a"]
