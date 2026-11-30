def area(width, height):
    return width * height


def size(width, height):  # |size
    return width * height


def total():
    return size(2, 3) + size(1, 1)


assert total() == 7
