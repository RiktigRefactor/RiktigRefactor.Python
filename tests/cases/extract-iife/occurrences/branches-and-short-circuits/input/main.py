def ratio(a, b):
    if not b:
        return 0
    elif a and a // b > 1:  # [a // b]
        return a // b
    return b and [a // b]


assert ratio(1, 0) == 0
assert ratio(6, 2) == 3
assert ratio(3, 2) == [1]
