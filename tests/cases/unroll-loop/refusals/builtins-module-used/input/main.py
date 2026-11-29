import builtins

builtins.range = lambda *arguments: [7]


def collect():
    out = []
    for value in range(2):  # |for
        out.append(value)
    return out


assert collect() == [7]
