def text():
    if 1 == 1:  # |if
        value = """first
        second
"""
        return value


assert text() == "first\n        second\n"
