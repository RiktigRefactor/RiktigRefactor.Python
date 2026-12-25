import math


class Order:
    def rounded(self):
        return 3

    def amount(self):
        return self.rounded()


class Room:
    def floor(self):
        return "ground"

    def label(self):
        return self.floor()


assert Order().amount() == 3
assert Room().label() + Room().floor() == "groundground"
assert math.floor(2.5) == 2
