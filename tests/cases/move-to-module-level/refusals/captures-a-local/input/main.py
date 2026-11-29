def outer():
    base = 1

    def add():  # |add
        return base + 1

    return add()


assert outer() == 2
