def sign(a, b):
    if a and b:  # |if
        return "both"
    else:
        return "not both"


assert sign(1, 1) == "both"
assert sign(1, 0) == "not both"
assert sign(0, 1) == "not both"
