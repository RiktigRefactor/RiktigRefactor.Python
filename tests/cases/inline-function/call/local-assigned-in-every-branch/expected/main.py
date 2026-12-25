def name(n):
    if n == 1:
        text = "one"
    elif n < 0:
        raise ValueError(n)
    else:
        text = "many"
    return text


def describe(n):
    if n == 1:
        text = "one"
    elif n < 0:
        raise ValueError(n)
    else:
        text = "many"
    result = text
    return result


assert [describe(1), describe(2)] == ["one", "many"]
try:
    describe(-1)
except ValueError:
    pass
else:
    raise AssertionError("no error for a negative number")
