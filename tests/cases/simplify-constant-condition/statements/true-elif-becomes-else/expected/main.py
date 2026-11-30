def grade(score):
    if score >= 90:
        return "A"
    else:
        return "B"


assert grade(95) == "A"
assert grade(60) == "B"
assert grade(10) == "B"
