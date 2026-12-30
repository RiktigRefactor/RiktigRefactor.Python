from _override import override as replaces


class Rounded(Exception):
    @replaces
    def __str__(self):
        return "2"


assert str(Rounded()) == "2"
