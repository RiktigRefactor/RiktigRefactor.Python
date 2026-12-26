class Priced:
    def total(self):  # |total
        return "priced"


class Order(Priced, dict):
    def take(self, key):
        return self.pop(key)


assert Order(a=1).take("a") == 1
