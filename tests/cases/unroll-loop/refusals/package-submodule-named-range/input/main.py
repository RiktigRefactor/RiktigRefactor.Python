import pkg.range

try:
    pkg.collect()
    called = True
except TypeError:
    called = False
assert not called
