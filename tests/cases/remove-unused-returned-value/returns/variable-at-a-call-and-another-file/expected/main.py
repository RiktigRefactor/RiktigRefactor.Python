from shapes import measure


def describe(side):
    area = measure(side)
    return f"{area}"


assert describe(3) == "9"
