from typing import Protocol, runtime_checkable


@runtime_checkable
class Labeled(Protocol):
    label: str


class Box:
    def __init__(self):
        self.label = "box"  # |label

    def text(self):
        return self.label


print(isinstance(Box(), Labeled), Box().text())
assert isinstance(Box(), Labeled)
