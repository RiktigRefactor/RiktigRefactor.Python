def pair(first, second):
    first = first + 1
    return [first, second]


def swapped(first, second):
    first = pair(second, first)  # |pair
    return first


assert swapped(1, 2) == [3, 1]
