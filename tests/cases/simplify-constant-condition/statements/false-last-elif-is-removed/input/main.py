def grade(score):
    result = "D"
    if score >= 90:
        result = "A"
    elif b"x" == b"y":  # |elif
        result = "never"
    return result


assert grade(95) == "A"
assert grade(10) == "D"
