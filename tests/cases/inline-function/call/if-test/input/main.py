def is_even(number):
    return number % 2 == 0


def parity(n):
    if is_even(n):  # |is_even
        return "even"
    return "odd"


assert parity(4) == "even"
assert parity(3) == "odd"
