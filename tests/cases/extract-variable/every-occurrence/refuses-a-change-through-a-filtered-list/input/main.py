class Line:
    def __init__(self, count):
        self.count = count


def update(lines):
    before = lines[0].count  # [lines[0].count]
    large = [line for line in lines if line.count]
    large[0].count = 50
    return before, lines[0].count


assert update([Line(1), Line(2)]) == (1, 50)
