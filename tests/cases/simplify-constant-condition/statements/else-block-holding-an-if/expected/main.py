def sign(number):
    if number < 0:
        return "negative"
    return "not negative"


assert sign(-2) == "negative"
assert sign(3) == "not negative"
