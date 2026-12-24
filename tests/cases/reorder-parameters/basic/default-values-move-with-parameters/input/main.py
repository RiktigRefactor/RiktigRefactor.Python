def join(a=(1), b=[2]):  # |join
    return a, b


assert join() == (1, [2])
assert join(3) == (3, [2])
assert join(3, 4) == (3, 4)
assert join()[1] is join(5)[1]
