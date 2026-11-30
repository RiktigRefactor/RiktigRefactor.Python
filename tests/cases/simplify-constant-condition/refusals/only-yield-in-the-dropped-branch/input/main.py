def numbers():
    if 0:  # |if
        yield 1
    return 2


assert list(numbers()) == []
