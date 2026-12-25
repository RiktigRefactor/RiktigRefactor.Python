def take(items):
    first = items.pop()  # [items.pop()]
    second = items.pop()
    return first, second


assert take([1, 2]) == (2, 1)
