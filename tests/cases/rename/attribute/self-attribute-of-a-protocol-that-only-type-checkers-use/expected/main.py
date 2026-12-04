from typing import Protocol


class Labeled(Protocol):
    label: str


class Box:
    def __init__(self):
        self.name = "box"

    def text(self):
        return self.name


print(Box().text())
assert Box().text() == "box"
