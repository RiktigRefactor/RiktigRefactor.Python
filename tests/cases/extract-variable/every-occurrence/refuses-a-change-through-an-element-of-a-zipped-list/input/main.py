class Line:
    def __init__(self, count):
        self.count = count


def update(lines):
    before = lines[0].count  # [lines[0].count]
    pairs = list(zip(lines, range(2)))
    pairs[0][0].count = 50
    return before, lines[0].count


assert update([Line(1), Line(2)]) == (1, 50)
