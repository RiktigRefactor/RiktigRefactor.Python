def show(a, b):
    if a:  # |if
        if b:
            text = t"""{(1 +
            2)}"""
            return text
    return ""


assert show(1, 1).interpolations[0].expression == "(1 +\n            2)"
assert show(1, 0) == ""
