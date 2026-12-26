def sums(a, b):
    total = (lambda a, b: a +  # the first
             b)
    first = (total(a, b))  # the second
    a = 5
    return first, (total(a, b))


assert sums(1, 2) == (3, 7)
