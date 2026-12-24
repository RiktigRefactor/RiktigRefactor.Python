import arithmetic

assert arithmetic.difference() == 2
arithmetic.subtract = pow
assert arithmetic.difference() == 125
