def describe(n):
    words = []
    if n > 0:  # |if
        words.append("positive")
    # either way
    return (words,
            """two
    lines""")  # a pair


assert describe(1) == (["positive"], "two\n    lines")
assert describe(0) == ([], "two\n    lines")
