from .util.text import slug


class Limits:
    MAX_QTY = 99
    MIN_QTY = 1

    @staticmethod
    def clamp(qty):
        return max(1, min(99, qty))


class Product:
    kinds = ("book", "food")
    default_kind = "book"

    def __init__(self, name, price, kind=None):
        self.name = name
        self.price = price
        self.kind = kind or Product.default_kind
        self.__secret = len(name)

    def key(self):
        return slug(self.name) + "-" + str(self.__secret)

    @staticmethod
    def parse(text):
        name, _, rest = text.partition(":")
        return name.strip(), float(rest or 0)


class Cart:
    def __init__(self):
        self.lines = []
        self.notes = []

    def add(self, product, qty=1):
        from .util.events import Bus
        qty = Limits.clamp(qty)
        self.lines.append((product, qty))
        Bus.emit("added", product.name, qty)
        return self

    def total(self, pricing):
        amount = 0
        for product, qty in self.lines:
            amount += pricing(product.price, qty)
        return amount

    def names(self):
        return [p.name for p, _ in self.lines]
