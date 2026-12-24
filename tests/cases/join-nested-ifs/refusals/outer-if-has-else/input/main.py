def name(a, b):
    result = "a"
    if a:  # |if
        if b:
            result = "both"
    else:
        result = "neither"
    return result


assert name(1, 1) == "both"
assert name(1, 0) == "a"
assert name(0, 1) == "neither"
