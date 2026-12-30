from _override import override


def rounded(override):
    class Rounded(Exception):
        def __str__(self):  # |__str__
            return "2"

    return Rounded()


assert str(rounded(len)) == "2"
