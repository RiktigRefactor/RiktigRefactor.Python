def outer(count):
    def inner(depth, tax):
        if depth == 0:
            return tax
        return inner(depth - 1, 5) + 1

    return inner(count, 5)


assert outer(3) == 8
