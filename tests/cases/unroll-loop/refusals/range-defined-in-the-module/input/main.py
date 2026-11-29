def range(*arguments):
    return [10, 20]


def collect():
    out = []
    for value in range(2):  # |for
        out.append(value)
    return out


assert collect() == [10, 20]
