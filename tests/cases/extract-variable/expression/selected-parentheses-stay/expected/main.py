def area(width, margin, height):
    full_width = width + margin
    return (full_width) * height


assert area(1, 2, 3) == 9
