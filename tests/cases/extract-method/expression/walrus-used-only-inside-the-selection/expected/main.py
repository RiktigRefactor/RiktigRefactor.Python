def length_squared(items):
    return (n := len(items)) * n

def describe(items):
    return (length_squared(items)) + 1


assert describe([1, 2, 3]) == 10
