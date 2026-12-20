def make():
    if 1 == 1.0:  # |if
        def add(a):
            return a + offset
    else:
        def add(a):
            return a - offset
        unused = lambda: offset
    offset = 1
    return add


assert make()(1) == 2
