def sums(a, b):
    first = (a +  # the first
             b)  # the second
    a = 5
    return first, (a + b)  # [a + b]


assert sums(1, 2) == (3, 7)
