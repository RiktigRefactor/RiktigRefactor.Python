def count(items):
    unit = "items"
    if not items:
        return 0, unit
    rest, unread = count(items[1:])
    return rest + 1, unit  # |unit


def size(items):
    number, unread = count(items)
    return number


assert size([5, 6]) == 2
