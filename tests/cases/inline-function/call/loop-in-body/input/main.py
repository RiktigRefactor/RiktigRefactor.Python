def total(items):
    result = 0
    for item in items:
        result += item
    return result


def report(values):
    return total(values)  # |total


assert report([1, 2, 3]) == 6
