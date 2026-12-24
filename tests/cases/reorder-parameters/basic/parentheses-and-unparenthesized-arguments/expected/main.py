def join(b=0, a=0):
    return list(a), b


assert (join)((((3))), ((1), 2)) == ([1, 2], 3)
assert join(a=(x for x in [1])) == ([1], 0)
assert join(a=(x for x in [1])) == ([1], 0)
