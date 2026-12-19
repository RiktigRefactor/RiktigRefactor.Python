limit = 10
count = 1


def heading(text):
    return f"== {text} =="


def scale(value, factor):
    return value * factor


def limited(value):
    return min(value, limit)
