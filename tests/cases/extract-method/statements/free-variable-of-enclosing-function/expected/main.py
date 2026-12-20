def extracted(n, offset):
    shifted = n + offset
    doubled = shifted * 2
    return shifted, doubled

def outer(offset):
    def inner(n):
        shifted, doubled = extracted(n, offset)
        return doubled

    return inner


assert outer(1)(2) == 6
