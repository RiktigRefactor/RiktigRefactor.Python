def join(a=0, b=0):  # |join
    return list(a), b


assert (join)(((1), 2), (((3)))) == ([1, 2], 3)
assert join(x for x in [1]) == ([1], 0)
assert join((x for x in [1])) == ([1], 0)
