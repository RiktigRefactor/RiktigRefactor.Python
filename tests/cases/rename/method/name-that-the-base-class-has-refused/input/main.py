class Prices(dict):
    def setdefault(self, key, default=None):  # |setdefault
        return 5


assert Prices().setdefault("a") == 5
