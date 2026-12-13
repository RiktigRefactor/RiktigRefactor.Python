import shop.catalog.prices

module = getattr(shop.catalog, "pri" + "ces")
names = [name for name in vars(module) if name[0] != "_"]

assert names == ["price"]
