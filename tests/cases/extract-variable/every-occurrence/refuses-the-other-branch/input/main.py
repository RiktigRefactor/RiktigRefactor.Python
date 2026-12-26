def choose(size, small):
    if small:
        return size + 0  # [size]
    return size + 1


assert choose(3, True) == 3
assert choose(3, False) == 4
