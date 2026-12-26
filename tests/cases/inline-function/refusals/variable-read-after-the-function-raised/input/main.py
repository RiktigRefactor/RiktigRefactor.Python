def parsed(text):
    value = 0
    value = value + int(text)
    return value


def read(text):
    value = -1
    try:
        value = parsed(text)  # |parsed
    except ValueError:
        pass
    return value


assert [read("7"), read("x")] == [7, -1]
