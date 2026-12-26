class Line:
    def __init__(self, count):
        self.count = count


def update(lines):
    before = lines[0].count  # [lines[0].count]
    smallest = min(lines, key=lambda line: line.count)
    smallest.count = 50
    return before, lines[0].count


assert update([Line(1), Line(2)]) == (1, 50)
