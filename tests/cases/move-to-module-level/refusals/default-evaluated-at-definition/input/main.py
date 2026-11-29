def outer(values=[]):
    def add(item, seen=values):  # |add
        return item

    return add(1)


assert outer() == 1
