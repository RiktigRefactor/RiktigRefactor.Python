def numbers():
    value = 1  # [value = 1]
    yield value


assert list(numbers()) == [1]
