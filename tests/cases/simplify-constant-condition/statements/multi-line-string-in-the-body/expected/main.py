def text():
    value = """first
        second
"""
    return value


assert text() == "first\n        second\n"
