def last(items):
    n = 1
    later = (n := item for item in items)
    first = n
    n = 2  # |n
    next(later)
    return first, n


assert last([9]) == (1, 9)
