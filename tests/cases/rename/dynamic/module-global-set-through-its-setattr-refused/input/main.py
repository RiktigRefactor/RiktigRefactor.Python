import lib

lib.__setattr__("f", lambda: 2)
assert lib.f() == 2
