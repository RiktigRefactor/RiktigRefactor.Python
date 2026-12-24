def subtract(a, b):  # |subtract
    return a - b


assert t"{subtract(5, 3)}".interpolations[0].expression == "subtract(5, 3)"
