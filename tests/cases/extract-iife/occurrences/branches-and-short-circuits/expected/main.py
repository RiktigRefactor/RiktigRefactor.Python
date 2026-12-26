def ratio(a, b):
    total = lambda a, b: a // b
    if not b:
        return 0
    elif a and total(a, b) > 1:
        return total(a, b)
    return b and [total(a, b)]


assert ratio(1, 0) == 0
assert ratio(6, 2) == 3
assert ratio(3, 2) == [1]
