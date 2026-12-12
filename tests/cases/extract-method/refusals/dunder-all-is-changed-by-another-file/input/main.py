import pricing

pricing.__all__.append("doubled")
try:
    from pricing import *
except AttributeError:
    star_import_worked = False
else:
    star_import_worked = True

assert pricing.price(4) == 9
assert not star_import_worked
