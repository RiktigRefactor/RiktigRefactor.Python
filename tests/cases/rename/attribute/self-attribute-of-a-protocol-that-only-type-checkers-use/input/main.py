from typing import Protocol


class Labeled(Protocol):
    label: str


class Box:
    def __init__(self):
        self.label = "box"  # |label

    def text(self):
        return self.label


print(Box().text())
assert Box().text() == "box"
