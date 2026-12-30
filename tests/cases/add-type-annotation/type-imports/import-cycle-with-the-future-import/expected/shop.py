import printing


class Line:
    pass


class Order:
    lines = [1]


assert printing.lines_of(Order()) == [1]
