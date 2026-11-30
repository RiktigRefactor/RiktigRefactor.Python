def total(items):
    result = 0
    for item in items:
        result += item
    return result


def report(values):
    items = values
    result = 0
    for item in items:
        result += item
    return result


assert report([1, 2, 3]) == 6
