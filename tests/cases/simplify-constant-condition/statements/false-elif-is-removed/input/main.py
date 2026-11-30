def grade(score):
    if score >= 90:
        return "A"
    elif "a" > "b":  # |elif
        return "never"
    elif score >= 50:
        return "C"
    else:
        return "D"


assert grade(95) == "A"
assert grade(60) == "C"
assert grade(10) == "D"
