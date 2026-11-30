def numbers():
    if 0:  # |if
        yield 0
    yield 1


assert list(numbers()) == [1]
