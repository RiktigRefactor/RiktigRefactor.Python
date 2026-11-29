def collect():
    out = []
    for value in range(1000, 1002):  # |for
        out.append(value)
    return out


assert collect() == [1000, 1001]
