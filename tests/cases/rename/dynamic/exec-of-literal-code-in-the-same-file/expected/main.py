def fresh():
    return 1


namespace = {}
exec("double = lambda x: 2 * x", namespace)
assert namespace["double"](fresh()) == 2
