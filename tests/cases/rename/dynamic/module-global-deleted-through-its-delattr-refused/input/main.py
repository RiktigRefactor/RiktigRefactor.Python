import lib

lib.__delattr__("f")
try:
    lib.f
except AttributeError:
    print("deleted")
