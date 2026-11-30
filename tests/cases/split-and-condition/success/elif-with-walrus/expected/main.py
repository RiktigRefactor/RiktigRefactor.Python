def describe(n, items):
    if n < 0:
        return "negative"
    elif (count := len(items)):
        if count > n:
            return f"{count} items"
    return "other"


assert describe(-1, []) == "negative"
assert describe(1, [1, 2]) == "2 items"
assert describe(5, [1, 2]) == "other"
assert describe(0, []) == "other"
