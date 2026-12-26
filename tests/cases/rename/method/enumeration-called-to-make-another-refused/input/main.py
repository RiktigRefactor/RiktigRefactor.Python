import enum


class Shades(enum.Enum):
    def total(self):  # |total
        return "shades"


class Other:
    def total(self):
        return "other"


assert Shades("Color", "RED").total(Other()) == "shades"
