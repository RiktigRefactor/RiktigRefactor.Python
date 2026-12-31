from _override import override


class Price:
    def __total(self):
        return 1


class Rounded(Price):
    def __total(self):  # |__total
        return 2

    def show(self):
        return self.__total()


assert Rounded().show() == 2
