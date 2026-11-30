def describe(n):
    if n < 0:
        word = "negative"
        return word
    else:
        word = "other"
        return word


assert describe(-1) == "negative"
assert describe(1) == "other"
