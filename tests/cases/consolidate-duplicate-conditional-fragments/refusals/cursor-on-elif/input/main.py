def describe(n):
    if n < 0:
        word = "negative"
    elif n == 0:  # |elif
        word = "zero"
    else:
        word = "positive"
    return word


assert describe(0) == "zero"
