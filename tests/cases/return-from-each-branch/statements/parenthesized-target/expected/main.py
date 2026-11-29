def parity(number):
    if number % 2:
        return "odd"
    else:
        return "even"


assert parity(3) == "odd"
assert parity(4) == "even"
