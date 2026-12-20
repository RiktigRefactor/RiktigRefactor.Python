class T:
    def describe(self):
        return "T"

    @staticmethod
    def get():
        return {"tea": 3}


class Prices:
    def describe(self):
        return "Prices"


match T.get():
    case {"tea": price}:
        pass
assert price == 3
