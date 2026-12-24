def show(a, b):
    if a:  # |if
        if b:
            text = f"""{(1 +
            2)=}"""
            return text
    return ""


assert show(1, 1) == "(1 +\n            2)=3"
assert show(1, 0) == ""
