from _override import override


class Rounded(Exception):
    def __str__(self):
        def text():  # |text
            return "2"

        return text()


assert str(Rounded()) == "2"
