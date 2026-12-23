def lines(a, b):
    if a:
        if b:
            text = """\
one
    two
"""
            return text + str(max(1,
                2))
    return ""


assert lines(1, 1) == "one\n    two\n2"
assert lines(1, 0) == ""
