from shapes import measure


def describe(side):
    area = measure(side)
    return str(area)


assert describe(3) == "9"
