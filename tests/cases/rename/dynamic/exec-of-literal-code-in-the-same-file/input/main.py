def helper():  # |helper
    return 1


namespace = {}
exec("double = lambda x: 2 * x", namespace)
assert namespace["double"](helper()) == 2
