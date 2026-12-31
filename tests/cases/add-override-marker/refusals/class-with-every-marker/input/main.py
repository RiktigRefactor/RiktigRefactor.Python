from _override import override


class Rounded(Exception):  # |Rounded
    @override
    def __str__(self):
        return "2"


assert str(Rounded()) == "2"
