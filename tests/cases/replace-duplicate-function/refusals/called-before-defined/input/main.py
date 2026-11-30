def area(width):
    return width


try:
    size(1)
    raise AssertionError("size does not exist yet")
except NameError:
    pass


def size(width):  # |size
    return width
