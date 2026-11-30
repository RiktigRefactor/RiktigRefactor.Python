def grade(score):
    if 0 > 1:  # |if
        return "impossible"
    elif score >= 90:
        return "A"
    else:
        return "B"


assert grade(95) == "A"
assert grade(10) == "B"
