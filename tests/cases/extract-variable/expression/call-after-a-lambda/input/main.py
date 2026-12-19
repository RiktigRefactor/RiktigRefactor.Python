def apply(change, value):
    return change(value)


def doubled_sum(numbers):
    return apply(lambda n: n * 2, sum(numbers))  # [sum(numbers)]


assert doubled_sum([1, 2]) == 6
