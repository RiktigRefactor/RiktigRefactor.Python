class Order:
    def __total(self):  # |__total
        return 3

    def label(self):
        return self.__total()


assert Order().label() == 3
