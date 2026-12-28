import pickle


class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


Kind = pickle.loads(b"c__main__\nOrder\n.")


class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
