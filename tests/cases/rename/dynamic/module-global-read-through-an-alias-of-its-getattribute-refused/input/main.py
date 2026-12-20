import lib

read = lib.__getattribute__
assert read("f")() == 1
