size = 5


def use(items):
    if (size := len(items)):  # |if
        pass
    return size


assert use([1]) == 1
