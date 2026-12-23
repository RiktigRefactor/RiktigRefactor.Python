def sign(a, b):
    result = "neither"
    if a:  # |if
        if b:
            result = "both"
        else:
            result = "only a"
    return result


assert sign(1, 1) == "both"
assert sign(1, 0) == "only a"
assert sign(0, 1) == "neither"
