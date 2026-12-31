import price as typing

try:
    typing.override
except AttributeError:
    found = False
else:
    found = True

assert not found and repr(typing.Rounded()) == "2"
