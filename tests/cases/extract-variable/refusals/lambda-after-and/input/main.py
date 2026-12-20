def is_senior(has_age, age):
    return has_age and (lambda: age)() > 64  # [lambda: age]


assert is_senior(True, 70)
