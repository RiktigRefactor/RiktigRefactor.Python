def apply(change, value):
    return change(value)


def doubled_sum(numbers):
    total = sum(numbers)
    return apply(lambda n: n * 2, total)


assert doubled_sum([1, 2]) == 6
