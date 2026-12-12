try:
    from pricing import *
except AttributeError:
    from pricing import price

    star_import_worked = False
else:
    star_import_worked = True

assert price(4) == 9
assert not star_import_worked
