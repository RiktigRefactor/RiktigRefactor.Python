def grade(score):
    result = "D"
    if score >= 90:
        result = "A"
    return result


assert grade(95) == "A"
assert grade(10) == "D"
