def area(width, height):
    return width * height


def room(w, h):
    return area(w, h)  # |area


assert room(2, 3) == 6
