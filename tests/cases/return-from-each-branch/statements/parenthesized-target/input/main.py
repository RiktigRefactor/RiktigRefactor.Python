def parity(number):
    if number % 2:
        (kind) = "odd"
    else:
        kind = "even"
    return kind  # |kind


assert parity(3) == "odd"
assert parity(4) == "even"
