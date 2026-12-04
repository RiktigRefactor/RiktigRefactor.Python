"""Code at the top level of a module, and in class bodies, comprehensions, and type-annotated functions."""

import string
from typing import Protocol

words = "the quick brown fox jumps over the lazy dog the end".split()
counts: dict[str, int] = {}
longest = ""
for word in words:
    counts[word] = counts.get(word, 0) + 1
    if len(word) > len(longest):
        longest = word
print(longest, sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:3])

index = 0
pairs = []
while index + 1 < len(words):
    left, right = words[index], words[index + 1]
    pairs.append(left[0] + right[0])
    index += 2
else:
    pairs.append("end")
print(pairs, index)

vowels = [letter for letter in string.ascii_lowercase if letter in "aeiou"]
table = {row: [row * column for column in range(1, 4)] for row in range(1, 4)}
print(vowels, table, [cell for line in table.values() for cell in line if cell % 2])


class Shape(Protocol):
    def area(self) -> float: ...


class Grid:
    size = 3
    cells = []
    for number in range(size):
        cells.append(number * number)
    total = sum(cells)
    shades = {name: level for level, name in enumerate(("dark", "mid", "light"))}
    largest = max(cells, key=lambda cell: -cell)

    def __init__(self, width: int, *, scale: int = size) -> None:
        self.width = width
        self.scale = scale

    def area(self) -> int:
        size = self.width * self.scale
        return size * size + self.total

    def __repr__(self) -> str:
        return f"Grid({self.width!r}, {self.scale})"


class Cube(Grid):
    size = Grid.size + 1

    def area(self) -> int:
        sides = 6
        return sides * super().area()


shapes: list[Shape] = [Grid(2), Cube(1, scale=2)]
for shape in shapes:
    print(shape, shape.area(), shape.size, f"{shape.area():>{shape.size + 4}}|")
print(Grid.cells, Grid.number, Grid.total, Grid.shades, Grid.largest)


def scaled(value, /, by=2, *rest, offset=0, **named):
    result = value * by + offset
    for extra in rest:
        result += extra
    for key in sorted(named):
        result += len(key) * named[key]
    return result


print(scaled(1), scaled(1, 3, 4, 5), scaled(2, offset=1, ab=10), scaled(*[1, 2], **{"offset": 3}))

state = "start"
steps = []
for character in "ab-9-x!":
    match character:
        case "-":
            state = "dash"
        case "a" | "b" | "x" as found if state != "dash":
            state = "letter " + found
        case digit if digit.isdigit():
            state = "digit " + digit
        case _:
            state = "other"
    steps.append(state)
print(steps)

try:
    ratio = len(words) / (len(counts) - len(set(words)))
except ZeroDivisionError as error:
    ratio = str(error)
finally:
    finished = True
print(ratio, finished)

first, *middle, last = sorted(set(words))
print(first, len(middle), last, (lambda start, stop: start + stop)(first, last))
