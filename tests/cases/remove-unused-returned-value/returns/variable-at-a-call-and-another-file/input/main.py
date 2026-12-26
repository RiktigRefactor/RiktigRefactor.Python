from shapes import measure


def describe(side):
    area, corners = measure(side)  # |corners
    return str(area)


assert describe(3) == "9"
