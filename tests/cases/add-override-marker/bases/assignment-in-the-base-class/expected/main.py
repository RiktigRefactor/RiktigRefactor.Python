from _override import override


class Price:
    def _unknown(self):
        raise NotImplementedError

    total = _unknown


class Rounded(Price):
    @override
    def total(self):
        return 2


assert Rounded().total() == 2
