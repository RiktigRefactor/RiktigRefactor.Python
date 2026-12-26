class Line:
    def __init__(self, count):
        self.count = count


def update(line, manager):
    before = line.count * 2  # [line.count * 2]
    with manager(line) as same:
        same.count = 50
    return before, line.count * 2


from contextlib import nullcontext

assert update(Line(1), nullcontext) == (2, 100)
