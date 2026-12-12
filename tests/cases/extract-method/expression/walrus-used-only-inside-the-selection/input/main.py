def describe(items):
    return ((n := len(items)) * n) + 1  # [(n := len(items)) * n]


assert describe([1, 2, 3]) == 10
