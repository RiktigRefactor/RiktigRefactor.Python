def countdown():
    out = []
    for step in range(3, 0, -1):  # |for
        out.append(step)
    return out


assert countdown() == [3, 2, 1]
