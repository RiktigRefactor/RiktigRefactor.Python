def join(a=1, b=2):  # |join
    return a, b


join.__defaults__ = (3, 4)
assert join() == (3, 4)
