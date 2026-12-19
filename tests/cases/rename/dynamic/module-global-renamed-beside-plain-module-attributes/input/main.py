import lib

assert lib.__name__ == "lib"
assert lib.__doc__ == "The library."
assert lib.f() == 1
name = "f"
assert name == "f"
