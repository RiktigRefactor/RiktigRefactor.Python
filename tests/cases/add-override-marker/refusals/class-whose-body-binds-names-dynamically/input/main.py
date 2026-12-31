from _override import override


class Rounded(Exception):
    locals()["over" + "ride"] = len

    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2"
