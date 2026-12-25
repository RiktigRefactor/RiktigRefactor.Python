class Order:
    __match_args__ = ("total",)

    def total(self):  # |total
        return 3


match Order():
    case Order(found):
        assert found() == 3
