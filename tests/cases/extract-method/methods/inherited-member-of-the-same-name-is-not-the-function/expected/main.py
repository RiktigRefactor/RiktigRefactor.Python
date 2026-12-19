from shop import Sale

assert Sale().price(4) == 9
assert Sale().doubled(4) == "from the base class"
