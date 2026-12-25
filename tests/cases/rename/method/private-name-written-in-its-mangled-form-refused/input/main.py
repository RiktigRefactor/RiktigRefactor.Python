class Order:
    def _Order__total(self):  # |_Order__total
        return 3

    def label(self):
        return self.__total()


assert Order().label() == 3
