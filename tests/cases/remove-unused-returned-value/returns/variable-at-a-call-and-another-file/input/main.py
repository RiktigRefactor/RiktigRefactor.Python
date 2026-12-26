from shapes import measure


def describe(side):
    area, corners = measure(side)  # |corners
    return f"{area}"


assert describe(3) == "9"
