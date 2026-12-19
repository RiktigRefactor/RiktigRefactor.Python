def extracted(value, factor):
    return value * factor

def scaled(values, factor):
    return [extracted(value, factor) for value in values]


assert scaled([1, 2], 3) == [3, 6]
