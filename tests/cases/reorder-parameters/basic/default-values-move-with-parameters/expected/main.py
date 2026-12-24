def join(b=[2], a=(1)):
    return a, b


assert join() == (1, [2])
assert join(a=3) == (3, [2])
assert join(4, 3) == (3, 4)
assert join()[1] is join(a=5)[1]
