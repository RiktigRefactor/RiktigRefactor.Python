class Price:
    """A price."""

    __slots__ = ("amount", "_currency")
    __hash__ = None


class Sale(Price):
    __slots__ = ("reduction",)


class Shop:
    __match_args__ = ("name",)
    name = "shop"
