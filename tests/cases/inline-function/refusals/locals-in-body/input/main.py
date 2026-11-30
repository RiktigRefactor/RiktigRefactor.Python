def names(a):
    return sorted(locals())


def run(x):
    return names(x)  # |names


assert run(1) == ["a"]
