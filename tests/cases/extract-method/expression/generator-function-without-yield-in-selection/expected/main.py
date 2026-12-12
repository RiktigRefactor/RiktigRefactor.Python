def extracted(value):
    return value * 2

def numbers(values):
    for value in values:
        yield extracted(value)


assert list(numbers([1, 2])) == [2, 4]
