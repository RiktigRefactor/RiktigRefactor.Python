class Meter:
    def __init__(self):
        self.reading = 0

    def __mul__(self, factor):
        self.reading += factor
        return self.reading


def read_twice(meter):
    first = meter * 1  # [meter * 1]
    second = meter * 1
    return first, second


assert read_twice(Meter()) == (1, 2)
