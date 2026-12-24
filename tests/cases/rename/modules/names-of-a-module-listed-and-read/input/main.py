import lib

found = {name: getattr(lib, name) for name in dir(lib)}
assert found["hel" + "per"]() == 1
