import prices

namespace = getattr(prices.price, "__globals__")
names = [name for name in namespace if name[0] != "_"]

assert names == ["price"]
