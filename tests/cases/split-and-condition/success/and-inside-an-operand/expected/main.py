def both(a, b):
    return a and b


def check(a, b, c):
    result = []
    if both(a and b, True):
        if c:
            result.append("body")
    return result


assert check(1, 1, 1) == ["body"]
assert check(1, 0, 1) == []
assert check(1, 1, 0) == []
