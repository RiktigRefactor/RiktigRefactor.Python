def sign(number):
    if not 1:  # |if
        return "never"
    else:
        if number < 0:
            return "negative"
        return "not negative"


assert sign(-2) == "negative"
assert sign(3) == "not negative"
