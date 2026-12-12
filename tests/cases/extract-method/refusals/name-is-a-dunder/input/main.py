import sys


def missing(name):
    return name + "!" if name else ""  # [name + "!"]


try:
    sys.modules[__name__].nothing
except AttributeError:
    assert missing("a") == "a!"
else:
    raise AssertionError("the module has no attribute nothing")
