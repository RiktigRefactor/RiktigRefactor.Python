class T:
    def describe(self):
        return "T"


class Prices:
    @staticmethod
    def get():  # |get
        return {"tea": 3}

    def describe(self):
        return "Prices"


match Prices.get():
    case {"tea": price}:
        pass
assert price == 3
