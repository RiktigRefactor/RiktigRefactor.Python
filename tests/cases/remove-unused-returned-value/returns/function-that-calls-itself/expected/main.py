def count(items):
    unit = "items"
    if not items:
        return 0
    rest = count(items[1:])
    return rest + 1


def size(items):
    number = count(items)
    return number


assert size([5, 6]) == 2
