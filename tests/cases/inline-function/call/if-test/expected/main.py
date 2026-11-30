def is_even(number):
    return number % 2 == 0


def parity(n):
    number = n
    if number % 2 == 0:
        return "even"
    return "odd"


assert parity(4) == "even"
assert parity(3) == "odd"
