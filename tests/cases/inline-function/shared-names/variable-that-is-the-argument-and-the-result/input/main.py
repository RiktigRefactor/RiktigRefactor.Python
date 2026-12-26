def name_of(count, word):
    if count:
        word = "one"
    return word


def describe(count):
    word = "none"
    word = name_of(count, word)  # |name_of
    return word


assert [describe(1), describe(0)] == ["one", "none"]
