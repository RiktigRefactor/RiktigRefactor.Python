from _override import override


try:
    from colorama import Fore
except ImportError:

    class Fore:
        pass


from fancy_prices import Fancy


class Price:
    def total(self):
        return 1


class Rounded(Price, Fancy):
    @override
    def total(self):
        return 2


assert Rounded().total() == 2 and Fore
