def describe(n):
    if n < 0:
        word = "negative"
    else:
        word = "other"
    return word  # |return


assert describe(-1) == "negative"
assert describe(1) == "other"
