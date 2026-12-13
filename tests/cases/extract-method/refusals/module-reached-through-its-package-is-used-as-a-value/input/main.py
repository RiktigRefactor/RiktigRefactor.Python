import shop.prices

module = shop.prices
names = [name for name in vars(module) if name[0] != "_"]

assert names == ["price"]
