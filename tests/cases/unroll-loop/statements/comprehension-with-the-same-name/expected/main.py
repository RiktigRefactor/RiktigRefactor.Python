def triangles():
    out = []
    size = 1
    out.append(sum([size for size in range(size + 1)]))
    size = 2
    out.append(sum([size for size in range(size + 1)]))
    size = 3
    out.append(sum([size for size in range(size + 1)]))
    return out


assert triangles() == [1, 3, 6]
