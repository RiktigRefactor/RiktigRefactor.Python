import kit
import kit.tools
import tables
from kit import lazy_part, parts
from kit.parts import area as area_of
from shapes import *
from tables import *
from tables import scale

log = []


class Report:
    title = tables.heading("report")
    tables = None
    first = scale(2, factor=3)
    scale = staticmethod(scale)
    from kit.parts import area

    def lines(self):
        yield self.title
        yield f"{self.first} {self.scale(1, factor=5)}"
        yield f"{Report.area(width=2, height=3)} {tables.heading(text='inner')}"


class Steps:
    values = []
    for number in range(3):
        values.append(parts.area(number, 2))
        if number == 1:
            parts = kit.fallback
    total = sum(values)


def lazily(name):
    import kit.tools as tools

    return tools.join(name, sep="-"), kit.version


try:
    from kit.parts import volume
except ImportError:

    def volume(width, height, depth=1):
        return -width * height * depth


def replaced():
    global limit
    before = limit
    limit = limit + before
    return before, limit


print(*Report().lines(), sep="\n")
print(Steps.values, Steps.total)
print(kit.tools.join("ab", sep="+"), lazily("cd"))
print(lazy_part.area(2, 2), area_of(height=4, width=1))
print(volume(1, 2), perimeter(side=3), corners, count)
print(replaced(), limit, tables.limit)
tables.limit = 50
print(tables.limited(70), limit)
for shape in (Square(2), Circle(1)):
    match shape:
        case Square(side=side):
            print("square", side, shape.grow(by=side).side)
        case _:
            print("other", shape.grow(by=1).side)
