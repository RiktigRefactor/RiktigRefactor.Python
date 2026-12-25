def numbers():
    if False and (yield 1):  # |if
        return 2
    return 3


assert list(numbers()) == []
