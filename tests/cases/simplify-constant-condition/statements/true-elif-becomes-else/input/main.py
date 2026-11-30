def grade(score):
    if score >= 90:
        return "A"
    elif 1:  # |elif
        return "B"
    elif score >= 50:
        return "C"
    else:
        return "D"


assert grade(95) == "A"
assert grade(60) == "B"
assert grade(10) == "B"
