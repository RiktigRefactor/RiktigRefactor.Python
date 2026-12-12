def extracted(self, value):
    return self.items.count(value)

class Bag:
    def __init__(self):
        self.items = [1, 2, 2]

    def twos(self, value):
        return extracted(self, value)


assert Bag().twos(2) == 2
