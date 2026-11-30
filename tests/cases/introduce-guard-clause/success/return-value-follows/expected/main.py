def describe(n):
    words = []
    if not n > 0:
        return (words,
                """two
    lines""")
    words.append("positive")
    # either way
    return (words,
            """two
    lines""")  # a pair


assert describe(1) == (["positive"], "two\n    lines")
assert describe(0) == ([], "two\n    lines")
