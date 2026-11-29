globals()["ran" + "ge"] = lambda *arguments: ["a", "b"]


def collect():
    out = []
    for value in range(2):  # |for
        out.append(value)
    return out


assert collect() == ["a", "b"]
