def describe(flag):  # |flag
    return type(flag).__name__


assert describe(1) == "int"
assert describe(True) == "bool"
assert describe(1.0) == "float"
