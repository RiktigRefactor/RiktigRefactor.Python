def area(width, height):
    return width * height


def room(size):
    width = size + 1
    height = size + 2
    return (width * height) + width


assert room(1) == 8
