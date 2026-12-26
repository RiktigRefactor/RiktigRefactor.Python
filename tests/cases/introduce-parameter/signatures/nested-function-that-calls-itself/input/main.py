def outer(count):
    def inner(depth):
        if depth == 0:
            return 5  # [5]
        return inner(depth - 1) + 1

    return inner(count)


assert outer(3) == 8
