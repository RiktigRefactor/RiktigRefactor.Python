from _override import override


class Price:
    @override
    def __eq__(self, other):
        return True


assert Price() == 1
