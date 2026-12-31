class Rounded(Exception):
    def __str__(self):  # |__str__
        return "2"


from _override import override  # noqa: E402

assert str(Rounded()) == "2" and override
