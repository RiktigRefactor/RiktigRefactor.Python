def triangles():
    out = []
    for size in range(1, 4):  # |for
        out.append(sum([size for size in range(size + 1)]))
    return out


assert triangles() == [1, 3, 6]
