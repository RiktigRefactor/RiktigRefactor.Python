def collect(items):
    out = []
    for item in items:  # |for
        out.append(item)
    return out


assert collect((1, 2)) == [1, 2]
